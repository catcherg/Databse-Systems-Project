# Medical Center Management System (Simple MySQL Edition)

A beginner-friendly MySQL database for a multi-specialty medical center.

## What is inside `database/`

- **15 tiny tables**, **2 summary views**, and **4 basic triggers**
- Plain SQL types only (`INT`, `VARCHAR`, `DATE`, `TIME`, `DECIMAL`, `TEXT`, `BOOLEAN`) — no stored procedures, no JSON, no generated columns, no `ENUM`s

| File | What it does |
|---|---|
| `database/schema.sql` | Creates `medical_center`, 15 tables, 2 views, and 4 basic triggers |
| `database/seed.sql` | Inserts barebones sample data (2 patients, 3 specialties, 4 cases) |
| `database/queries.sql` | Basic `SELECT` queries + trigger demos covering every requirement |
| `docs/DESIGN.md` | Short explanation of every table, view, and trigger |

## How to run (in order)

```bash
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql
mysql -u root -p < database/queries.sql
```

Or run those three files in order inside MySQL Workbench / your SQL editor.
