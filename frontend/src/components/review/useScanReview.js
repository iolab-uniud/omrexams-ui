import { useEffect, useRef, useState } from 'react';
import { manualAPI } from '../../api/client';
import { questionsInRange } from '../../utils/reviewPages';

// Page navigation, rotation draft and question scope for one student's scans.
// `reload` must refresh studentData without clearing it, so unsaved answer
// drafts survive saving a rotation.
export default function useScanReview({ workingDir, studentData, reload, onError, onRotated, busy = false }) {
  const studentKey = studentData ? `${workingDir}/${studentData.student_id}` : '';
  const pages = studentData?.pages ?? [];
  const [index, setIndex] = useState(0);
  const [rotated, setRotated] = useState(false);
  const [saving, setSaving] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const lastStudent = useRef('');

  useEffect(() => {
    if (!studentKey || lastStudent.current === studentKey) return;
    lastStudent.current = studentKey;
    setIndex(0);
    setRotated(false);
    setShowAll(false);
  }, [studentKey]);

  const current = Math.min(index, Math.max(pages.length - 1, 0));
  const blocked = busy || rotated || saving;
  const page = pages[current];
  const answers = studentData?.answers_status ?? [];

  const go = (delta) => {
    if (blocked) return;
    setIndex(Math.min(Math.max(current + delta, 0), Math.max(pages.length - 1, 0)));
  };

  const saveRotation = async () => {
    if (!page || saving) return;
    setSaving(true);
    try {
      await manualAPI.rotateScan({
        working_dir: workingDir,
        student_id: studentData.student_id,
        page: page.page,
      });
      setRotated(false);
      await reload();
      onRotated?.(page.page);
    } catch (e) {
      onError?.(e.response?.data?.detail || 'Errore durante il salvataggio della rotazione.');
    } finally {
      setSaving(false);
    }
  };

  return {
    pages,
    page,
    index: current,
    pageCount: pages.length,
    range: page?.range ?? page?.inferred_range ?? null,
    rangeInferred: !page?.range && Boolean(page?.inferred_range),
    answers,
    visibleAnswers: questionsInRange(answers, page?.range ?? page?.inferred_range, showAll),
    showAll,
    setShowAll,
    rotated,
    saving,
    blocked,
    goPrevious: () => go(-1),
    goNext: () => go(1),
    toggleRotation: () => { if (!saving) setRotated(value => !value); },
    cancelRotation: () => { if (!saving) setRotated(false); },
    saveRotation,
  };
}
