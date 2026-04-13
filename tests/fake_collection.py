from types import SimpleNamespace
from typing import Dict, List

from bson import ObjectId
from pymongo.errors import DuplicateKeyError


class FakeUsersCollection:
    def __init__(self):
        self._docs: List[Dict] = []

    def insert_one(self, doc: Dict):
        if any(existing["email"] == doc["email"] for existing in self._docs):
            raise DuplicateKeyError("duplicate email")

        new_doc = dict(doc)
        new_doc["_id"] = ObjectId()
        self._docs.append(new_doc)
        return SimpleNamespace(inserted_id=new_doc["_id"])

    def find_one(self, query: Dict):
        for doc in self._docs:
            matched = True
            for key, value in query.items():
                if doc.get(key) != value:
                    matched = False
                    break
            if matched:
                return dict(doc)
        return None
