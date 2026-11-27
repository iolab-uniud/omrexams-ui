export default function StopTaskButton({ onStop, stopping, label, disabled = false }) {
  return (
    <button
      type="button"
      onClick={onStop}
      disabled={disabled || stopping}
      className="shrink-0 rounded-lg bg-red-600 px-4 py-2 font-semibold text-white hover:bg-red-700 disabled:opacity-50"
    >
      {stopping ? 'Interruzione in corso...' : label}
    </button>
  );
}
