export function searchCorrectedStudents(mapping, roster, search) {
  const names = new Map(roster.map(student => [student.student_id, student.fullname || '']));
  const query = search.trim().toLocaleLowerCase();
  return Object.keys(mapping)
    .map(student_id => ({ student_id, fullname: names.get(student_id) || '' }))
    .filter(student => !query ||
      student.student_id.toLocaleLowerCase().includes(query) ||
      student.fullname.toLocaleLowerCase().includes(query))
    .sort((a, b) => a.student_id.localeCompare(b.student_id, undefined, { numeric: true }));
}
