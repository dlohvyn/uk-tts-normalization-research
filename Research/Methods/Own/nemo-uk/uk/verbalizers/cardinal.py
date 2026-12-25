"""Verbalize the canonical CARDINAL token."""
import pynini
from ..graph_utils import GraphFst, NEMO_CHAR, read_field

class CardinalFst(GraphFst):
    def __init__(self, deterministic=True):
        if not deterministic:
            raise NotImplementedError('Ukrainian MVP is deterministic only')
        super().__init__(name='cardinal', kind='verbalize', deterministic=deterministic)
        spoken = pynini.closure(NEMO_CHAR - '"', 1)
        self.fst = self.delete_tokens(read_field('integer', spoken)).optimize()
