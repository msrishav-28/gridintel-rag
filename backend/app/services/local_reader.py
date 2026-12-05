"""Extract an answer span from retrieved evidence when no remote provider is available."""

import threading

from app.core.config import get_settings


class LocalReader:
    model_id = "deepset/tinyroberta-squad2"
    revision = "12b287c9df677e28b07f0a023850dba68c997dbf"

    def __init__(self):
        self._pipeline = None
        self._lock = threading.Lock()

    def answer(self, question, chunks):
        import torch
        from transformers import AutoModelForQuestionAnswering, AutoTokenizer

        with self._lock:
            if self._pipeline is None:
                path = get_settings().LOCAL_READER_PATH
                name = path or self.model_id
                revision = None if path else self.revision
                self._tokenizer = AutoTokenizer.from_pretrained(name, revision=revision)
                self._pipeline = AutoModelForQuestionAnswering.from_pretrained(name, revision=revision).eval()
            best = None
            # Reserve room for evidence even if a user pastes a long question.
            question = self._tokenizer.decode(self._tokenizer.encode(
                question, add_special_tokens=False, truncation=True, max_length=100))
            for chunk in chunks:
                passage = chunk["content"]
                inputs = self._tokenizer(question, passage, truncation="only_second", max_length=384,
                                         stride=96, return_overflowing_tokens=True, return_offsets_mapping=True)
                for index, offsets in enumerate(inputs["offset_mapping"]):
                    fields = {key: torch.tensor([inputs[key][index]]) for key in self._tokenizer.model_input_names
                              if key in inputs}
                    with torch.inference_mode():
                        logits = self._pipeline(**fields)
                    allowed = torch.tensor([i == 0 or segment == 1 for i, segment in
                                            enumerate(inputs.sequence_ids(index))])
                    starts = logits.start_logits[0].masked_fill(~allowed, -torch.inf).softmax(0)
                    ends = logits.end_logits[0].masked_fill(~allowed, -torch.inf).softmax(0)
                    null = float(starts[0] * ends[0])
                    starts[0] = ends[0] = 0
                    scores = (starts[:, None] * ends[None, :]).triu().tril(31)
                    start, end = divmod(int(scores.argmax()), len(offsets))
                    confidence = float(scores[start, end])
                    if confidence >= 0.35 and confidence > null and (best is None or confidence > best[0]):
                        best = confidence, passage[offsets[start][0]:offsets[end][1]], chunk
        if best is None:
            return None, []
        _, answer, source = best
        page = f", page {source['page_number']}" if source.get("page_number") else ""
        return f"{answer} [Source: {source['doc_name']}{page}]", [source]


local_reader = LocalReader()
