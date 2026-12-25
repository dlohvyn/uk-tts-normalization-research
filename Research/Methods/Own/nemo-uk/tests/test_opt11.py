"""Native optimization API contracts; no model weights downloaded."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from comparison_metrics import compare_records
from uk_tn_runtime import RuntimeConfig,HybridRuntime
from uk_tn_runtime.probe_cache import ProbeCache
from uk_tn_runtime.batching import pack
from uk_tn_runtime.mlm import masked_logits,verify_architecture
from nemo_text_processing.text_normalization.uk import hypothesis_analysis as ha
from nemo_text_processing.text_normalization.uk import sentence_candidates as sc
from unittest.mock import patch
from types import SimpleNamespace


class NativeTests(unittest.TestCase):
    def test_config(self):
        self.assertEqual(RuntimeConfig().optimization_profile,"h1")
        for name in ("h2d","h2e"):
            self.assertEqual(RuntimeConfig(mode="hybrid_pll",semantic_head_path="unused",
                                          optimization_profile=name).optimization_profile,name)
            with self.assertRaises(ValueError):
                RuntimeConfig(optimization_profile=name)
        with self.assertRaises(ValueError):
            RuntimeConfig(optimization_profile="unknown")

    def test_instance_cache_and_lazy_loading(self):
        c=RuntimeConfig(mode="hybrid_pll",semantic_head_path="unused",optimization_profile="h2e")
        with patch("uk_tn_runtime.runtime.load",return_value=object()):
            a,b=HybridRuntime(c),HybridRuntime(c)
        self.assertIsInstance(a.probe_cache,ProbeCache)
        self.assertIsNot(a.probe_cache,b.probe_cache)
        self.assertIsNone(a.providers.mlm)
        self.assertIsNone(a.providers._batcher)
        self.assertIsNone(HybridRuntime().probe_cache)

    def test_tied_paths(self):
        import pynini
        graph=pynini.union(*(pynini.cross("x",s) for s in ("z","a","m","q")))
        with patch.object(ha,"_classifier_for",return_value=graph),patch.object(sc,"_classifier_for",return_value=graph):
            for k in (1,2,3,8):
                args=("x",ha.ReadingProfile.STRICT,None,None,k,2.)
                self.assertEqual(ha._shared_path_candidates(*args),ha._path_candidates(*args))

    def test_pack(self):
        import torch
        jobs=[({"input_ids":torch.zeros((1,n),dtype=torch.long)},[1,2],[]) for n in (4,5,4)]
        self.assertEqual(pack(jobs,4),[[(0,0,1),(0,1,2),(2,0,1),(2,1,2)],[(1,0,1),(1,1,2)]])

    def test_projection(self):
        import torch
        from transformers import XLMRobertaConfig,XLMRobertaForMaskedLM
        torch.manual_seed(23)
        model=XLMRobertaForMaskedLM(XLMRobertaConfig(vocab_size=41,hidden_size=16,
            num_hidden_layers=1,num_attention_heads=4,intermediate_size=32,
            max_position_embeddings=32,pad_token_id=1)).eval()
        verify_architecture(model)
        inputs={"input_ids":torch.tensor([[0,7,8,2],[0,9,10,2]]),
                "attention_mask":torch.ones((2,4),dtype=torch.long)}
        rows,cols=torch.tensor([0,1]),torch.tensor([1,2])
        with torch.inference_mode():
            torch.testing.assert_close(model(**inputs).logits[rows,cols,:],
                                       masked_logits(model,inputs,rows,cols),atol=1e-6,rtol=1e-5)


class ComparisonTests(unittest.TestCase):
    def example(self):
        return [{"id":"a","output_sha256":"o","decision_sha256":"d",
                 "scores":[{"key":"x","pll":-10.,"mean_pll":-2.,
                            "span_mean_pll":-1.,"tokens":5,"span_tokens":1}]}]

    def test_tolerance(self):
        a,b=self.example(),self.example()
        b[0]["scores"][0]["pll"]+=.0005
        self.assertTrue(compare_records(a,b)["passed"])
        b[0]["scores"][0]["pll"]+=.01
        self.assertFalse(compare_records(a,b)["passed"])

    def test_rank_and_output_guard(self):
        a,b=self.example(),self.example()
        b[0]["decision_sha256"]="other"
        b[0]["output_sha256"]="other"
        result=compare_records(a,b)
        self.assertEqual(result["decision_or_rank_mismatches"],1)
        self.assertEqual(result["output_mismatches"],1)
        self.assertFalse(result["passed"])

    def test_empty_or_error_rejected(self):
        a=self.example()
        a[0]["scores"]=[]
        self.assertFalse(compare_records(a,a)["passed"])
        a[0]["scores"]=[{"key":"x","error":"ValueError"}]
        self.assertFalse(compare_records(a,a)["passed"])

    def test_workload_guard(self):
        a,b=self.example(),self.example()
        b[0]["scores"][0]["tokens"]=6
        self.assertFalse(compare_records(a,b)["passed"])
        b[0]["scores"][0]["key"]="y"
        self.assertEqual(compare_records(a,b)["scorer_inventory_mismatches"],1)


if __name__ == "__main__":
    unittest.main()
