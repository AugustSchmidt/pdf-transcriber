"""A page that keeps failing must not keep the job running forever."""
import asyncio
from types import SimpleNamespace

from pdf_transcriber.core.state_manager import StateManager
from pdf_transcriber.core.transcription import _MAX_PAGE_ATTEMPTS, TranscriptionEngine

CALL_LIMIT = 50


def _transcribe(tmp_path, bad_pages, total_pages=5, chunk_size=1):
    """Transcribe with a stub in place of Marker; return (output, pages asked for per call)."""
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    state = StateManager(tmp_path / "out", "paper")
    state.create_job(str(pdf), total_pages, "markdown", "balanced")
    calls = []

    async def process_chunk(pdf_path, pages, total):
        calls.append(list(pages))
        if len(calls) > CALL_LIMIT:
            raise KeyboardInterrupt("still retrying")
        if bad_pages & set(pages):
            raise RuntimeError("model error")
        return {page: f"This is the transcribed text of page {page}." for page in pages}

    engine = TranscriptionEngine.__new__(TranscriptionEngine)
    engine._process_chunk = process_chunk
    processor = SimpleNamespace(pdf_path=str(pdf), total_pages=total_pages)
    try:
        output = asyncio.run(
            engine.transcribe_streaming(processor, "markdown", state, chunk_size=chunk_size)
        )
    except RuntimeError as error:
        output = error
    return output, calls, state


def test_failing_page_is_skipped_after_the_attempt_limit(tmp_path):
    output, calls, state = _transcribe(tmp_path, bad_pages={2})

    assert calls.count([2]) == _MAX_PAGE_ATTEMPTS
    assert [c for c in calls if c != [2]] == [[1], [3], [4], [5]]
    assert all(f"text of page {n}." in output for n in (1, 3, 4, 5))
    assert state.get_pending_pages() == [2]  # a later run tries it again


def test_unchunked_run_stops_too(tmp_path):
    output, calls, _ = _transcribe(tmp_path, bad_pages={2}, chunk_size=0)

    assert calls == [[1, 2, 3, 4, 5]] * _MAX_PAGE_ATTEMPTS
    assert isinstance(output, RuntimeError)


def test_run_without_failures_asks_for_each_page_once(tmp_path):
    _, calls, state = _transcribe(tmp_path, bad_pages=set(), chunk_size=2)

    assert calls == [[1, 2], [3, 4], [5]]
    assert state.get_pending_pages() == []
