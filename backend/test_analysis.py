import httpx

from .analysis import classify
from .evaluate import evaluate


def test_labelled_smoke_set(monkeypatch):
    monkeypatch.delenv("CUEAI_OLLAMA_MODEL",raising=False)
    result = evaluate()
    assert result["classification_correct"]/result["samples"]>=0.9
    assert result["owner_correct"]/result["samples"]>=0.9


def test_model_outage_disclosed_and_manual_never_sent(monkeypatch):
    monkeypatch.setenv("CUEAI_OLLAMA_MODEL","fixture")
    calls = []
    def offline(*args,**kwargs):
        calls.append(args)
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(httpx,"post",offline)
    a = classify("Unclear","GTS","GTS","P1",synthetic=True)
    assert a["needs_review"] and a["provider_warning"]
    classify("Private manual notes","Support","Support","P2")
    assert len(calls)==1
