"""Pure benchmark bookkeeping tests; no neural inference."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from benchmark_hybrid import quantile,timing_stats,schedule,summarize_runs,MODES
sys.path.pop(0)

def test_quantile():
    assert quantile([1,2,3,4],.5)==2.5
    assert quantile([2],.95)==2

def test_invalid_timings():
    with pytest.raises(ValueError):
        timing_stats([float("nan")])

def test_schedule():
    order=schedule(4)
    assert all(set(r)==set(MODES) for r in order)
    assert len({r[0] for r in order})==4

def test_stability_and_counts():
    r={"id":"r","output":"два","decisions":None,"exact_sentence":True,
       "seconds":.01,"analysis_seconds":.004,"selection_seconds":.006,
       "provider_calls":{"semantic":1,"parser":0,"pll":2}}
    run={"records":[r],"masked_rows":4,"forward_batches":2}
    m=summarize_runs([run,run])
    assert m["output_stable"] and m["latency"]["samples"]==2
    assert m["provider_calls"]["pll"]==4
    assert m["latency"]["median_ms"]==10
    changed={**run,"records":[{**r,"output":"дві"}]}
    assert not summarize_runs([run,changed])["output_stable"]
