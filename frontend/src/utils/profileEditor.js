export function renameVariant(config, previousName, proposedName) {
  const name = proposedName.trim();
  if (!name || !Object.hasOwn(config.profiles, previousName)) {
    throw new Error('Indica un nome di variante non vuoto.');
  }
  if (name !== previousName && Object.hasOwn(config.profiles, name)) {
    throw new Error('Esiste già una variante con questo nome.');
  }
  const rename = value => value === previousName ? name : value;
  const selector = { ...config.profile_selector, default: rename(config.profile_selector.default) };
  if (selector.non_empty !== undefined) selector.non_empty = rename(selector.non_empty);
  if (selector.mapping) selector.mapping = Object.fromEntries(Object.entries(selector.mapping).map(([value, profile]) => [value, rename(profile)]));
  if (selector.rules) selector.rules = selector.rules.map(rule => ({ ...rule, profile: rename(rule.profile) }));
  return {
    ...config,
    profiles: Object.fromEntries(Object.entries(config.profiles).map(([key, profile]) => [rename(key), profile])),
    profile_selector: selector
  };
}

export function orderedSelector(selector) {
  return {
    default: selector.default,
    rules: [
      ...Object.entries(selector.mapping || {}).map(([value, profile]) => ({
        column: selector.column, operator: 'equals', value, profile
      })),
      ...(selector.non_empty ? [{ column: selector.column, operator: 'not_empty', profile: selector.non_empty }] : [])
    ]
  };
}
