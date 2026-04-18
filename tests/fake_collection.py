from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pymongo.errors import DuplicateKeyError


class FakeUsersCollection:
    def __init__(self):
        self._docs: List[Dict] = []

    def id_for_email(self, email: str) -> str:
        target = email.strip().lower()
        for doc in self._docs:
            if doc.get("email") == target:
                return str(doc["_id"])
        raise KeyError(email)

    def insert_one(self, doc: Dict):
        if any(existing["email"] == doc["email"] for existing in self._docs):
            raise DuplicateKeyError("duplicate email")
        un = doc.get("userName")
        if un and any(existing.get("userName") == un for existing in self._docs):
            raise DuplicateKeyError("duplicate userName")

        new_doc = dict(doc)
        new_doc["_id"] = ObjectId()
        self._docs.append(new_doc)
        return SimpleNamespace(inserted_id=new_doc["_id"])

    def find(self, filter_dict: Optional[Dict[str, Any]] = None, projection: Optional[Dict[str, Any]] = None):
        """Subset of PyMongo find: returns a list of documents (for tests)."""
        filter_dict = filter_dict or {}
        out: List[Dict] = []
        for doc in self._docs:
            if filter_dict:
                matched = all(doc.get(k) == v for k, v in filter_dict.items())
            else:
                matched = True
            if not matched:
                continue
            row = dict(doc)
            if projection:
                for key, val in projection.items():
                    if val == 0 and key in row:
                        del row[key]
            else:
                row.pop("passwordHash", None)
            out.append(row)
        return out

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

    def update_one(self, query: Dict, update: Dict):
        for index, doc in enumerate(self._docs):
            matched = True
            for key, value in query.items():
                if doc.get(key) != value:
                    matched = False
                    break
            if not matched:
                continue

            set_values = update.get("$set", {})
            updated_doc = dict(doc)
            updated_doc.update(set_values)
            self._docs[index] = updated_doc
            return SimpleNamespace(matched_count=1, modified_count=1)

        return SimpleNamespace(matched_count=0, modified_count=0)

    def delete_one(self, query: Dict):
        for index, doc in enumerate(self._docs):
            matched = True
            for key, value in query.items():
                if doc.get(key) != value:
                    matched = False
                    break
            if matched:
                del self._docs[index]
                return SimpleNamespace(deleted_count=1)

        return SimpleNamespace(deleted_count=0)
