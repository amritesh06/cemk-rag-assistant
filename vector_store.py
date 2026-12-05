"""
Small, dependency-light vector store (numpy only) that replaces ChromaDB.

Why: ChromaDB needs the native library "hnswlib", and Windows Application Control /
Smart App Control can block that DLL ("An Application Control policy has blocked this file").
This store keeps vectors in a .npy file and texts/metadata in a .json file, and does
exact cosine search - more than fast enough for a few thousand chunks.
"""
import os
import json

import numpy as np


def _atomic_write(path, writer):
    tmp = path + ".tmp"
    writer(tmp)
    os.replace(tmp, path)


class LocalVectorStore:
    def __init__(self, persist_dir, collection, embedding):
        self.dir, self.name, self.emb = persist_dir, collection, embedding
        os.makedirs(persist_dir, exist_ok=True)
        self._json = os.path.join(persist_dir, f"{collection}.json")
        self._npy = os.path.join(persist_dir, f"{collection}.npy")
        self._reset()
        self._load()

    # ------------------------------------------------------------ internals
    def _reset(self):
        self.ids, self.texts, self.metas = [], [], []
        self.vecs = np.zeros((0, 0), dtype=np.float32)
        self._stamp = None

    def _file_stamp(self):
        try:
            return (os.path.getmtime(self._json), os.path.getmtime(self._npy))
        except OSError:
            return None

    def _load(self):
        stamp = self._file_stamp()
        if stamp is None:
            self._reset()
            return
        with open(self._json, encoding="utf-8") as f:
            data = json.load(f)
        self.ids, self.texts, self.metas = data["ids"], data["texts"], data["metas"]
        self.vecs = np.load(self._npy)
        self._stamp = stamp

    def _refresh(self):
        """Pick up changes made by another process (e.g. ingest_kb.py while Streamlit is running)."""
        if self._file_stamp() != self._stamp:
            self._load()

    @staticmethod
    def _normalize(m):
        m = np.asarray(m, dtype=np.float32)
        n = np.linalg.norm(m, axis=-1, keepdims=True)
        n[n == 0] = 1.0
        return m / n

    # ------------------------------------------------------------ public API
    def count(self):
        self._refresh()
        return len(self.ids)

    def add_documents(self, documents, ids=None, save=True):
        """Add (or replace, when the id already exists) documents."""
        self._refresh()
        if not documents:
            return
        if ids is None:
            start = len(self.ids)
            ids = [f"doc-{start + i}" for i in range(len(documents))]
        new_vecs = self._normalize(self.emb.embed_documents([d.page_content for d in documents]))

        index = {i: n for n, i in enumerate(self.ids)}
        append_vecs = []
        for doc, did, vec in zip(documents, ids, new_vecs):
            if did in index:                                   # upsert
                n = index[did]
                self.texts[n], self.metas[n], self.vecs[n] = doc.page_content, dict(doc.metadata), vec
            else:
                index[did] = len(self.ids)
                self.ids.append(did)
                self.texts.append(doc.page_content)
                self.metas.append(dict(doc.metadata))
                append_vecs.append(vec)
        if append_vecs:
            add = np.vstack(append_vecs)
            self.vecs = add if self.vecs.size == 0 else np.vstack([self.vecs, add])
        if save:
            self.save()

    def save(self):
        os.makedirs(self.dir, exist_ok=True)
        def _w_npy(p):
            with open(p, "wb") as f:
                np.save(f, self.vecs, allow_pickle=False)
        _atomic_write(self._npy, _w_npy)

        def _w_json(p):
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"ids": self.ids, "texts": self.texts, "metas": self.metas}, f, ensure_ascii=False)
        _atomic_write(self._json, _w_json)
        self._stamp = self._file_stamp()

    def similarity_search(self, query, k=4):
        from langchain_core.documents import Document
        self._refresh()
        if not self.ids:
            return []
        q = self._normalize(self.emb.embed_query(query))
        scores = self.vecs @ q
        top = np.argsort(-scores)[:k]
        return [Document(page_content=self.texts[i], metadata=dict(self.metas[i])) for i in top]

    def delete_collection(self):
        for p in (self._json, self._npy):
            try:
                os.remove(p)
            except OSError:
                pass
        self._reset()
