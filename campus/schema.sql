CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    faculty TEXT NOT NULL,
    major TEXT NOT NULL,
    UNIQUE (faculty, major, name)
);
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY,
    number TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    class_id INTEGER NOT NULL REFERENCES classes(id)
);
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'teacher', 'student')),
    student_id INTEGER UNIQUE REFERENCES students(id),
    salt BLOB NOT NULL,
    digest BLOB NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    CHECK ((role = 'student') = (student_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS terms (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    starts TEXT NOT NULL,
    ends TEXT NOT NULL CHECK (ends >= starts)
);
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    seats INTEGER NOT NULL CHECK (seats > 0)
);
CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY,
    term_id INTEGER NOT NULL REFERENCES terms(id),
    course_id INTEGER NOT NULL REFERENCES courses(id),
    teacher_id INTEGER NOT NULL REFERENCES accounts(id),
    room_id INTEGER NOT NULL REFERENCES rooms(id),
    code TEXT NOT NULL,
    weekday INTEGER NOT NULL CHECK (weekday BETWEEN 1 AND 5),
    first INTEGER NOT NULL CHECK (first BETWEEN 1 AND 10),
    last INTEGER NOT NULL CHECK (last BETWEEN first AND 10),
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'returned', 'published')),
    note TEXT NOT NULL DEFAULT '',
    UNIQUE (term_id, code)
);
CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id),
    section_id INTEGER NOT NULL REFERENCES sections(id),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    UNIQUE (student_id, section_id)
);
CREATE TABLE IF NOT EXISTS grades (
    enrollment_id INTEGER PRIMARY KEY REFERENCES enrollments(id),
    score REAL CHECK (score BETWEEN 0 AND 100),
    state TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft', 'pending', 'returned', 'published')),
    note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS section_schedule ON sections (term_id, state, weekday);
CREATE INDEX IF NOT EXISTS enrolled_section ON enrollments (section_id, active);
