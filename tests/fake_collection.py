from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock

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


class _FakeLearningQuestionsCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key_list):
        def sort_key(doc):
            keys = []
            for field, _direction in key_list or []:
                if field == "order":
                    keys.append(doc.get("order", 0))
                elif field == "_id":
                    keys.append(str(doc.get("_id", "")))
                else:
                    keys.append(doc.get(field, ""))
            return tuple(keys)

        self._docs = sorted(self._docs, key=sort_key)
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeLearningQuestionsCollection:
    """In-memory stand-in for `learning_questions` used in API tests."""

    def __init__(self):
        self._docs: List[Dict] = []

    def insert_one(self, doc: Dict):
        new_doc = dict(doc)
        new_doc.setdefault("_id", ObjectId())
        self._docs.append(new_doc)
        return SimpleNamespace(inserted_id=new_doc["_id"])

    def insert_many(self, docs: List[Dict]):
        ids = []
        for d in docs:
            nd = dict(d)
            nd.setdefault("_id", ObjectId())
            self._docs.append(nd)
            ids.append(nd["_id"])
        return SimpleNamespace(inserted_ids=ids)

    def count_documents(self, filter_dict: Optional[Dict[str, Any]] = None, **kwargs) -> int:
        filter_dict = filter_dict or {}
        n = 0
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filter_dict.items()):
                n += 1
        return n

    def find(self, filter_dict: Optional[Dict[str, Any]] = None, projection: Optional[Dict[str, Any]] = None):
        filter_dict = filter_dict or {}
        matched: List[Dict] = []
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filter_dict.items()):
                row = dict(doc)
                if projection:
                    for key, val in projection.items():
                        if val == 0 and key in row:
                            del row[key]
                matched.append(row)
        return _FakeLearningQuestionsCursor(matched)


class _FakeMongoSortCursor:
    """Minimal PyMongo-like cursor with sort() and limit() for tests."""

    def __init__(self, docs: List[Dict]):
        self._docs = list(docs)

    def sort(self, key_list):
        for field, direction in key_list or []:
            reverse = direction < 0

            def sort_key(d):
                v = d.get(field)
                if isinstance(v, ObjectId):
                    return str(v)
                return v if v is not None else ""

            self._docs = sorted(self._docs, key=sort_key, reverse=reverse)
        return self

    def limit(self, n: int):
        self._docs = self._docs[: int(n)]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeLearningQuestionAttemptsCollection:
    def __init__(self):
        self._docs: List[Dict] = []

    def insert_many(self, docs: List[Dict]):
        ids = []
        for d in docs:
            nd = dict(d)
            nd.setdefault("_id", ObjectId())
            self._docs.append(nd)
            ids.append(nd["_id"])
        return SimpleNamespace(inserted_ids=ids)

    def find(self, filter_dict: Optional[Dict[str, Any]] = None):
        filter_dict = filter_dict or {}
        matched = [dict(d) for d in self._docs if all(d.get(k) == v for k, v in filter_dict.items())]
        return _FakeMongoSortCursor(matched)


class FakeLearningQuizResultsCollection:
    """In-memory stand-in for `learning_quiz_results` (one summary row per quiz submission)."""

    def __init__(self):
        self._docs: List[Dict] = []

    def insert_one(self, doc: Dict):
        nd = dict(doc)
        oid = nd.get("_id")
        if oid is None:
            oid = ObjectId()
            nd["_id"] = oid
        self._docs.append(nd)
        return SimpleNamespace(inserted_id=oid)

    def find(self, filter_dict: Optional[Dict[str, Any]] = None):
        filter_dict = filter_dict or {}
        matched = [dict(d) for d in self._docs if all(d.get(k) == v for k, v in filter_dict.items())]
        return _FakeMongoSortCursor(matched)

    def find_one(self, query: Dict[str, Any]):
        for doc in self._docs:
            matched = True
            for k, v in query.items():
                if doc.get(k) != v:
                    matched = False
                    break
            if matched:
                return dict(doc)
        return None

class _FakeLearningModulesCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key_list):
        def sort_key(doc):
            keys = []
            for field, _direction in key_list or []:
                keys.append(doc.get(field, ""))
            return tuple(keys)

        self._docs = sorted(self._docs, key=sort_key)
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeLearningModulesCollection:
    """In-memory stand-in for `learning_modules` used in API tests."""

    def __init__(self, docs: Optional[List[Dict[str, Any]]] = None):
        self._docs: List[Dict] = []
        for doc in docs or []:
            row = dict(doc)
            row.setdefault("_id", ObjectId())
            self._docs.append(row)

    def find(self, filter_dict: Optional[Dict[str, Any]] = None, projection: Optional[Dict[str, Any]] = None):
        filter_dict = filter_dict or {}
        matched: List[Dict] = []
        for doc in self._docs:
            include = True
            for key, value in filter_dict.items():
                if isinstance(value, dict) and "$ne" in value:
                    if doc.get(key) == value["$ne"]:
                        include = False
                        break
                elif doc.get(key) != value:
                    include = False
                    break
            if not include:
                continue
            row = dict(doc)
            if projection:
                kept = {}
                for field, should_include in projection.items():
                    if should_include and field in row:
                        kept[field] = row[field]
                row = kept
            matched.append(row)
        return _FakeLearningModulesCursor(matched)

    def find_one(self, filter_dict: Dict[str, Any], projection: Optional[Dict[str, Any]] = None):
        for doc in self._docs:
            include = True
            for key, value in filter_dict.items():
                if isinstance(value, dict) and "$ne" in value:
                    if doc.get(key) == value["$ne"]:
                        include = False
                        break
                elif doc.get(key) != value:
                    include = False
                    break
            if not include:
                continue
            row = dict(doc)
            if projection:
                kept = {}
                for field, should_include in projection.items():
                    if should_include and field in row:
                        kept[field] = row[field]
                row = kept
            return row
        return None

    def replace_one(self, query: Dict[str, Any], replacement: Dict[str, Any]):
        for idx, doc in enumerate(self._docs):
            matched = True
            for key, value in query.items():
                if doc.get(key) != value:
                    matched = False
                    break
            if matched:
                self._docs[idx] = dict(replacement)
                return SimpleNamespace(matched_count=1, modified_count=1)
        return SimpleNamespace(matched_count=0, modified_count=0)


class FakeLearningHistoryCollection:
    def __init__(self):
        self._docs: List[Dict] = []

    def insert_one(self, doc: Dict[str, Any]):
        row = dict(doc)
        row.setdefault("_id", ObjectId())
        self._docs.append(row)
        return SimpleNamespace(inserted_id=row["_id"])

    def find(self, filter_dict: Optional[Dict[str, Any]] = None, sort=None, limit: int = 0):
        filter_dict = filter_dict or {}
        rows = []
        for doc in self._docs:
            if filter_dict and not all(doc.get(k) == v for k, v in filter_dict.items()):
                continue
            rows.append(dict(doc))
        if sort:
            for key, direction in reversed(sort):
                reverse = direction == -1

                def _sort_key(row: Dict[str, Any], field: str = key) -> float:
                    val = row.get(field)
                    if hasattr(val, "timestamp"):
                        return val.timestamp()
                    return 0.0

                rows.sort(key=_sort_key, reverse=reverse)
        if limit and limit > 0:
            rows = rows[:limit]
        return rows


class FakeLearningProgressCollection:
    """In-memory `learning_progress` for API tests."""

    def __init__(self):
        self.docs: List[Dict[str, Any]] = []

    def find_one(self, query: Dict[str, Any], sort=None):
        uid = query.get("userId")
        mid = query.get("moduleId")
        rows = [d for d in self.docs if d.get("userId") == uid]
        if mid is not None:
            rows = [d for d in rows if d.get("moduleId") == mid]
        if not rows:
            return None
        if sort:
            key, direction = sort[0]
            rev = direction < 0

            def sort_key(d):
                v = d.get(key)
                if hasattr(v, "timestamp"):
                    return v.timestamp()
                return 0.0

            rows = sorted(rows, key=sort_key, reverse=rev)
        return dict(rows[0])

    def find(self, filter_dict: Optional[Dict[str, Any]] = None):
        filter_dict = filter_dict or {}
        matched = [dict(d) for d in self.docs if all(d.get(k) == v for k, v in filter_dict.items())]
        return _FakeMongoSortCursor(matched)

    def update_one(self, query: Dict[str, Any], update: Dict[str, Any], upsert=False):
        uid = query.get("userId")
        mid = query.get("moduleId")
        setv = update.get("$set", {})
        ins = update.get("$setOnInsert", {})
        for _i, d in enumerate(self.docs):
            if d.get("userId") == uid and d.get("moduleId") == mid:
                d.update(setv)
                return MagicMock(matched_count=1, modified_count=1)
        if upsert:
            row = dict(ins)
            row.update(setv)
            self.docs.append(row)
            return MagicMock(matched_count=0, upserted_id=1)
        return MagicMock(matched_count=0, modified_count=0)


class FakeUserProfilesCollection:
    def __init__(self):
        self._docs: List[Dict] = []

    def find_one(self, query: Dict[str, Any]):
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return dict(doc)
        return None

    def insert_one(self, doc: Dict[str, Any]):
        row = dict(doc)
        row.setdefault("_id", ObjectId())
        self._docs.append(row)
        return SimpleNamespace(inserted_id=row["_id"])

    def update_one(self, query: Dict[str, Any], update: Dict[str, Any]):
        for idx, doc in enumerate(self._docs):
            if all(doc.get(k) == v for k, v in query.items()):
                next_doc = dict(doc)
                next_doc.update(update.get("$set", {}))
                self._docs[idx] = next_doc
                return SimpleNamespace(matched_count=1, modified_count=1)
        return SimpleNamespace(matched_count=0, modified_count=0)
