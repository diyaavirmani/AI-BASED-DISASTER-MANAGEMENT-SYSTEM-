// The API stores times in UTC but sends them without a timezone suffix
// (e.g. "2026-12-20T08:15:00"). Browsers would read those as local time,
// so add the "Z" before parsing.
export const parseApiTime = (value) => {
  if (!value) {
    return null;
  }
  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(value);
  return new Date(hasZone ? value : `${value}Z`);
};

export const formatApiTime = (value) => {
  const date = parseApiTime(value);
  return date ? date.toLocaleString() : 'unknown';
};
