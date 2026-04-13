# BS-PMC-26-Team3

## MongoDB setup (`SincIt`)

1. Install dependency:
   - `pip install pymongo`
2. Optional: set custom Mongo URI:
   - PowerShell: `$env:MONGO_URI="mongodb://localhost:27017"`
3. Run:
   - `python setup_sincit_db.py`

The script creates this collection in `SincIt`:
- `users`

`users` fields:
- `fullName` (string, required)
- `email` (string, required, unique)
- `passwordHash` (string, required)
- `role` (`admin` or `user`, required)

It also creates schema validation and a unique email index.

## Backend API

1. Install dependencies:
   - `pip install -r requirements.txt`
2. Run API server:
   - `python main.py`
3. Endpoints:
   - `POST /api/users` with JSON body: `fullName`, `email`, `password`
   - `GET /api/users?email=<value>` or `GET /api/users?user_id=<value>`

## Tests

- Run all tests:
  - `python -m unittest discover -s tests -p "test_*.py"`
