import { useId } from 'react';

const studentLabel = ({ student_id, fullname }) => fullname ? `${student_id} — ${fullname}` : student_id;

export function findSelectedStudent(students, value) {
  const query = value.trim();
  return students.find(student => student.student_id === query || studentLabel(student) === query);
}

export default function StudentSearchInput({ students, value, onChange, ...inputProps }) {
  const listId = useId();
  return (
    <>
      <input {...inputProps} list={listId} autoComplete="off" placeholder="Cerca per matricola o cognome"
        value={value} onChange={(event) => onChange(event.target.value)} />
      <datalist id={listId}>
        {students.map(student => <option key={student.student_id} value={studentLabel(student)} />)}
      </datalist>
    </>
  );
}
