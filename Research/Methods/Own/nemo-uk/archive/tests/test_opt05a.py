"""OPT-05A synthetic encoder tests; no downloaded checkpoint."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from opt05a_encoder import encoder_type, PoolObserver


class PoolTests(unittest.TestCase):
    def fixture(self, *, limit=32, missing_target=False):
        import torch
        # Fixed synthetic fast-tokenizer result, with special tokens,
        # padding and offsets overlapping the original marked span.
        class Tokenizer:
            model_max_length=32
            def __call__(self, texts, **kw):
                n=len(texts)
                offsets=[[0,0],[0,1],[10,11] if not missing_target else [2,3],[0,0],[0,0]]
                return {"input_ids":torch.tensor([[0,3,4,2,1]]*n),
                        "attention_mask":torch.tensor([[1,1,1,1,0]]*n),
                        "offset_mapping":torch.tensor([offsets]*n),
                        "special_tokens_mask":torch.tensor([[1,0,0,1,1]]*n)}
        def model(**kw):
            ids=kw["input_ids"].float()
            return SimpleNamespace(last_hidden_state=torch.stack((ids,ids*2,ids*3),dim=-1))
        return SimpleNamespace(torch=torch,device="cpu",batch_size=2,max_tokens=limit,
                               tokenizer=Tokenizer(),model=model)

    def records(self):
        return [{"text":"x 7","start":2,"end":3,"surface":"7","shape":"integer"}]*3

    def test_sentence_features_identical(self):
        import numpy as np
        Encoder, reduced=encoder_type()
        e=self.fixture()
        base,bc=Encoder.encode(e,self.records(),"original")
        opt,oc=reduced(e,self.records(),"original")
        self.assertEqual(set(opt),{"sentence_mean"})
        np.testing.assert_array_equal(base["sentence_mean"],opt["sentence_mean"])
        self.assertEqual(bc,oc)
        self.assertEqual(len(oc),3)

    def test_target_validation_preserved(self):
        Encoder,reduced=encoder_type()
        for fn in (Encoder.encode,reduced):
            with self.assertRaisesRegex(ValueError,"No target"):
                fn(self.fixture(missing_target=True),self.records(),"original")

    def test_budget_validation_preserved(self):
        Encoder,reduced=encoder_type()
        for fn in (Encoder.encode,reduced):
            with self.assertRaisesRegex(ValueError,"Token budget"):
                fn(self.fixture(limit=4),self.records(),"original")

    def test_observer_counts(self):
        fn=lambda e,r,m: ("value",[])
        base=PoolObserver(fn,reduced=False)
        opt=PoolObserver(fn,reduced=True)
        for obj in (base,opt):
            self.assertEqual(obj(None,[1,2],"original"),("value",[]))
        self.assertEqual(base.stats()["pooled_vectors"],4)
        self.assertEqual(opt.stats()["pooled_vectors"],2)
        self.assertEqual(base.stats()["records"],opt.stats()["records"])

if __name__=="__main__":
    unittest.main()
