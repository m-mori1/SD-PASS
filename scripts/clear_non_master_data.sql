/*
  Deletes data from every table except the master tables for systems, system owners, and departments.
  This keeps the schema intact while removing all rows from dependent tables in dependency-safe order.
  Please ensure you have a backup and have validated foreign key dependencies before running.
*/

USE SystemDevelopment;
GO

SET XACT_ABORT ON;
BEGIN TRANSACTION;

DECLARE @delete_sql NVARCHAR(MAX);

WITH keep_tables AS (
  SELECT schema_name(schema_id) AS schema_name, name
  FROM sys.tables
  WHERE name IN ('systems', 'system_owners', 'departments')
),
target_tables AS (
  SELECT
    schema_name(schema_id) AS schema_name,
    name
  FROM sys.tables t
  WHERE NOT EXISTS (
    SELECT 1 FROM keep_tables k
    WHERE k.schema_name = schema_name(t.schema_id)
      AND k.name = t.name
  )
)
SELECT @delete_sql = STRING_AGG(
    'DELETE FROM ' + QUOTENAME(schema_name) + '.' + QUOTENAME(name) + ';',
    CHAR(13) + CHAR(10)
  ) WITHIN GROUP (
    ORDER BY
      CASE
        WHEN name = 'application_audit_events' THEN 0
        WHEN name = 'applications' THEN 1
        WHEN name = 'project_departments' THEN 2
        ELSE 3
      END
  )
FROM target_tables;

IF @delete_sql IS NULL
BEGIN
  PRINT '削除対象のテーブルはありません。';
END
ELSE
BEGIN
  PRINT '以下のDELETE文を実行します（実行順に注意）：';
  PRINT @delete_sql;
  EXEC sp_executesql @delete_sql;
END

COMMIT;

PRINT 'システム/担当者/部門マスタ以外のデータをすべて削除しました。必要があればマスタ再投入・再計算を実施してください。';
