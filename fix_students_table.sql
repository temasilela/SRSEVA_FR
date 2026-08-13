-- Fix students table to allow multiple sessions per student
BEGIN TRANSACTION;

-- Create new table with correct constraints
CREATE TABLE students_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    name TEXT NOT NULL,
    email TEXT,
    class_name TEXT NOT NULL DEFAULT 'Default',
    time_slot TEXT NOT NULL DEFAULT 'N/A',
    predicate_mark INTEGER,
    encoding TEXT NOT NULL,
    registered_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    name_normalized TEXT GENERATED ALWAYS AS (
        LOWER(TRIM(REPLACE(REPLACE(name, ' ', ''), '.', '')))
    ) STORED,
    UNIQUE(student_id, class_name),
    UNIQUE(name_normalized, class_name)
);

-- Copy existing data (excluding generated column)
INSERT INTO students_new (id, student_id, name, email, class_name, time_slot, predicate_mark, encoding, registered_on)
SELECT id, student_id, name, email, class_name, time_slot, predicate_mark, encoding, registered_on
FROM students;

-- Drop old table
DROP TABLE students;

-- Rename new table
ALTER TABLE students_new RENAME TO students;

COMMIT;
