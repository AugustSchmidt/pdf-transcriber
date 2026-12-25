"""The MCP tool must build the engine from the same settings as the CLI."""
import asyncio

import pymupdf
import pytest

from pdf_transcriber.config import Config
from pdf_transcriber.tools import transcribe


class FakeMCP:
    """Collects the functions that register() decorates."""

    def __init__(self):
        self.tools = {}

    def tool(self, *args, **kwargs):
        def decorate(function):
            self.tools[function.__name__] = function
            return function
        return decorate


@pytest.mark.parametrize("disabled", [True, False])
def test_mcp_tool_passes_table_extraction_setting(tmp_path, monkeypatch, disabled):
    """Without it the table processors are loaded, which forces Marker onto the CPU on a Mac."""
    pdf = tmp_path / "paper.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(pdf)
    captured = {}

    def fake_engine(**kwargs):
        captured.update(kwargs)
        raise RuntimeError("engine stub")

    monkeypatch.setattr(transcribe, "get_transcription_engine", fake_engine)
    mcp = FakeMCP()
    transcribe.register(mcp, Config(output_dir=tmp_path / "out", disable_table_extraction=disabled))

    with pytest.raises(RuntimeError, match="engine stub"):
        asyncio.run(mcp.tools["transcribe_pdf"](str(pdf)))

    assert captured["disable_table_extraction"] is disabled
