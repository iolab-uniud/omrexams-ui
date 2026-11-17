const normalizeName = (value) => value
  .normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '')
  .toLowerCase()
  .replace(/[^a-z0-9]+/g, ' ')
  .trim();

export const basename = (value) => value.split('/').pop()?.replace(/\.md$/i, '') || '';

const similarity = (left, right) => {
  const a = normalizeName(left);
  const b = normalizeName(right);
  if (!a || !b) return 0;
  const previous = Array.from({ length: b.length + 1 }, (_, index) => index);
  for (let i = 1; i <= a.length; i += 1) {
    let diagonal = previous[0];
    previous[0] = i;
    for (let j = 1; j <= b.length; j += 1) {
      const above = previous[j];
      previous[j] = Math.min(
        previous[j] + 1,
        previous[j - 1] + 1,
        diagonal + (a[i - 1] === b[j - 1] ? 0 : 1)
      );
      diagonal = above;
    }
  }
  return 1 - previous[b.length] / Math.max(a.length, b.length);
};

const matchesPattern = (pattern, files) => {
  const escaped = pattern.replace(/[.+^${}()|[\]\\]/g, '\\$&')
    .replace(/\*/g, '.*')
    .replace(/\?/g, '.');
  const matcher = new RegExp(`^${escaped}$`);
  return files.some((file) => matcher.test(file));
};

export const questionRuleGroups = (config) => [
  { profile: null, rules: config?.questions || [] },
  ...Object.entries(config?.profiles || {}).map(([profile, options]) => ({
    profile, rules: options.questions || []
  }))
];

const questionRuleKey = (profile, index) => profile === null ? index : JSON.stringify([profile, index]);

export const applyQuestionResolutions = (config, resolutions) => {
  const updated = structuredClone(config);
  for (const { profile, rules } of questionRuleGroups(updated)) {
    const target = profile === null ? updated : updated.profiles[profile];
    if (target.questions === undefined) continue;
    target.questions = rules.flatMap((rule, index) => {
      const resolution = resolutions[questionRuleKey(profile, index)];
      if (resolution?.exclude) return [];
      return [resolution?.file ? { ...rule, from: resolution.file } : rule];
    });
  }
  return updated;
};

export const findMissingQuestionReferences = (config, files) => (
  questionRuleGroups(config).flatMap(({ profile, rules }) => rules.reduce((issues, rule, ruleIndex) => {
    const reference = typeof rule?.from === 'string' ? rule.from : '';
    if (!reference) return issues;
    const exists = /[*?[{]/.test(reference)
      ? matchesPattern(reference, files)
      : files.includes(reference);
    if (exists) return issues;

    const base = basename(reference);
    const suggestions = files
      .map((file) => ({
        file,
        score: Math.max(similarity(base, basename(file)), similarity(reference, file))
      }))
      .filter(({ score }) => score >= 0.4)
      .sort((a, b) => b.score - a.score)
      .slice(0, 3);
    issues.push({ index: questionRuleKey(profile, ruleIndex), profile, reference, suggestions });
    return issues;
  }, []))
);
