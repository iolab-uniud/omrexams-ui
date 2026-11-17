export const parseTopicHeading = (heading) => {
  const topicMatch = heading.match(/\s*\{topic:#([\w-]+)\}\s*$/);
  return {
    text: heading.replace(/\s*\{topic:#[\w-]+\}\s*$/, '').trim(),
    topic: topicMatch?.[1] || ''
  };
};

export const normalizeTopic = (value) => value
  .trim()
  .replace(/^#/, '')
  .normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '')
  .toLowerCase()
  .replace(/[^a-z0-9_-]+/g, '-')
  .replace(/^-+|-+$/g, '');

export const formatTopicMarker = (enabled, topic) => (
  enabled && topic ? ` {topic:#${topic}}` : ''
);
