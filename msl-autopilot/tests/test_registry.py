from msl_autopilot.discovery.registry import ATS_KINDS, BOARD_KINDS, build_sources
from msl_autopilot.settings import config


def test_every_configured_endpoint_has_an_adapter():
    kinds = {c["endpoint"]["kind"] for c in config("targets")["companies"]}
    assert kinds <= set(ATS_KINDS)
    bkinds = {b["kind"] for b in config("boards")["sources"]}
    assert bkinds <= set(BOARD_KINDS)


def test_build_sources_parses_config():
    srcs = build_sources(include_llm_sources=False)
    labels = [s.source_label() for s in srcs]
    assert len(srcs) >= 25
    assert any(l.startswith("workday:") for l in labels) and any(l.startswith("ukg:") for l in labels) and any(l.startswith("talemetry:") for l in labels)
    assert all(s.queries for s in srcs)
