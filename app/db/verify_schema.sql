-- Run on the VM after schema_mysql8.sql:  mysql taxdesk < verify_schema.sql
-- STATUS: UNTESTED_ON_MYSQL (written without a MySQL server). Checks 1-4 must return ZERO rows; check 5 must show equal numbers.

-- 1. every table is InnoDB and utf8mb4
SELECT table_name, engine, table_collation FROM information_schema.tables
 WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE' AND (engine <> 'InnoDB' OR table_collation NOT LIKE 'utf8mb4%');

-- 2. no FLOAT / DOUBLE column and no DECIMAL that is not scale 2
SELECT table_name, column_name, data_type FROM information_schema.columns
 WHERE table_schema = DATABASE() AND (data_type IN ('float','double') OR (data_type = 'decimal' AND numeric_scale <> 2));

-- 3. tenant_id is always the first column (sessions is the documented exception: it is keyed by token_hash)
SELECT table_name FROM information_schema.columns
 WHERE table_schema = DATABASE() AND column_name = 'tenant_id' AND ordinal_position <> 1 AND table_name <> 'sessions';

-- 4. every foreign key into another tenant-owned table starts with tenant_id
SELECT table_name, constraint_name FROM information_schema.key_column_usage
 WHERE table_schema = DATABASE() AND referenced_table_name IS NOT NULL AND ordinal_position = 1
   AND referenced_table_name NOT IN ('tenants','users') AND column_name <> 'tenant_id';

-- 5. table count (16 expected for S1)
SELECT COUNT(*) AS tables_found, 16 AS tables_expected FROM information_schema.tables
 WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE';
