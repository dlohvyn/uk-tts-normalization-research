"""OPT-04B: packing and numerical checks with a tiny local random model."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from opt04b_batching import Batcher, pack, prepare, selector_type


class Tests(unittest.TestCase):
    def fixture(self):
        import torch
        from transformers import XLMRobertaConfig,XLMRobertaForMaskedLM
        from uk_tn_runtime.mlm import LocalMLM
        torch.manual_seed(29)
        class Tok:
            mask_token_id=4
            unk_token_id=3
            model_max_length=32
            def __call__(self,text,**kw):
                ids=[0]+[5+ord(c)%25 for c in text]+[2]
                return {"input_ids":torch.tensor([ids]),"attention_mask":torch.ones((1,len(ids)),dtype=torch.long),
                        "offset_mapping":torch.tensor([[(0,0)]+[(i,i+1) for i in range(len(text))]+[(0,0)]]),
                        "special_tokens_mask":torch.tensor([[1]+[0]*len(text)+[1]])}
        model=LocalMLM.__new__(LocalMLM)
        model.torch=torch
        model.device="cpu"
        model.batch_size=4
        model.max_tokens=32
        model.tokenizer=Tok()
        model.model=XLMRobertaForMaskedLM(XLMRobertaConfig(vocab_size=41,hidden_size=16,
            num_hidden_layers=1,num_attention_heads=4,intermediate_size=32,
            max_position_embeddings=40,pad_token_id=1)).eval()
        for k in ("forward_batches","masked_rows","projected_positions","full_equivalent_positions",
                  "projected_logit_elements","full_equivalent_logit_elements"):
            setattr(model,k,0)
        return model

    def test_positive_gain(self):
        model=self.fixture()
        req=[("ab",0,1),("cd",1,2),("ef",0,1)]
        ref=[model.score(*r) for r in req]
        before=model.forward_batches
        rows=model.masked_rows
        batcher=Batcher(model,enabled=True)
        got=batcher.score_many(req)
        self.assertEqual(model.forward_batches-before,2)
        self.assertEqual(model.masked_rows-rows,6)
        for a,b in zip(ref,got,strict=True):
            self.assertEqual((a.tokens,a.span_tokens),(b.tokens,b.span_tokens))
            for key in ("pll","mean_pll","span_mean_pll"):
                self.assertAlmostEqual(getattr(a,key),getattr(b,key),places=4)

    def test_no_gain(self):
        model=self.fixture()
        batcher=Batcher(model,enabled=True)
        self.assertIsNone(batcher.score_many([("abc",0,1),("def",0,1),("g",0,1)]))
        self.assertEqual(model.forward_batches,0)

    def test_pack_separates_lengths(self):
        model=self.fixture()
        jobs=[prepare(model,r) for r in [("ab",0,1),("c",0,1),("de",0,1)]]
        batches=pack(jobs,4)
        self.assertEqual(batches,[[(0,0,1),(0,1,2),(2,0,1),(2,1,2)],[(1,0,1)]])

    def test_failure_does_not_publish(self):
        batcher=Batcher(None,enabled=True)
        selector=SimpleNamespace(cache={})
        context=SimpleNamespace(text="x",span=SimpleNamespace(start=0,end=1))
        with patch.object(batcher,"score_many",side_effect=ValueError("invalid")):
            batcher.prefill(selector,context,["a","b"])
        self.assertEqual(selector.cache,{})
        self.assertEqual(batcher.fallbacks,1)

    def test_disabled_and_existing_cache(self):
        batcher=Batcher(None,enabled=False)
        selector=SimpleNamespace(cache={})
        context=SimpleNamespace(text="x",span=SimpleNamespace(start=0,end=1))
        batcher.prefill(selector,context,["a","b"])
        self.assertEqual(batcher.groups,0)
        batcher.enabled=True
        selector.cache[("pll","a",0,1)]="old"
        batcher.prefill(selector,context,["a","b"])
        self.assertEqual(batcher.groups,0)
        self.assertEqual(selector.cache[("pll","a",0,1)],"old")

if __name__=="__main__":
    unittest.main()
