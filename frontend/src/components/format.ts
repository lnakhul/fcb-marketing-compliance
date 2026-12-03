export function label(value: string): string {
  return value
    .replaceAll('_', ' ')
    .toLowerCase()
    .replace(/^\w/, (letter) => letter.toUpperCase());
}

export function formatDate(value: string): string {
  return new Date(value).toLocaleString();
}
