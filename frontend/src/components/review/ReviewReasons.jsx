import { describeReasons } from '../../utils/reviewReasons';

export default function ReviewReasons({ review, totalQuestions, className = '' }) {
  const reasons = describeReasons(review, totalQuestions);
  if (!reasons.length) return null;
  return (
    <ul className={`list-disc space-y-1 pl-5 text-sm text-amber-900 ${className}`}>
      {reasons.map(reason => <li key={reason}>{reason}</li>)}
    </ul>
  );
}
