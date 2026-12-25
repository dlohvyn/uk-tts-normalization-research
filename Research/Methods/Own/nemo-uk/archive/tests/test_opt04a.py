"""OPT-04A regression checks; tiny random XLM-R, no checkpoint download."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from opt04a_projection import masked_logits, verify_architecture


class ProjectionTests(unittest.TestCase):
    def test_random_xlmr_equivalence(self):
        import torch
        from transformers import XLMRobertaConfig, XLMRobertaForMaskedLM
        torch.manual_seed(23)
        model=XLMRobertaForMaskedLM(XLMRobertaConfig(vocab_size=41,hidden_size=16,
            num_hidden_layers=1,num_attention_heads=4,intermediate_size=32,
            max_position_embeddings=32,pad_token_id=1)).eval()
        verify_architecture(model)
        inputs={"input_ids":torch.tensor([[0,7,8,2,1],[0,9,10,11,2]]),
                "attention_mask":torch.tensor([[1,1,1,1,0],[1,1,1,1,1]])}
        rows,cols=torch.tensor([0,1]),torch.tensor([1,3])
        with torch.inference_mode():
            full=model(**inputs).logits[rows,cols,:]
            reduced=masked_logits(model,inputs,rows,cols)
        self.assertEqual(tuple(reduced.shape),(2,41))
        torch.testing.assert_close(full,reduced,rtol=1e-5,atol=1e-6)
        model.train()
        with self.assertRaises(ValueError):
            verify_architecture(model)

if __name__=="__main__":
    unittest.main()
