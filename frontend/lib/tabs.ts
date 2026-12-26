/** Where the tabs of the sources stand along the edge of the page, from 0 to 1. A tab stands at its
 * passage; those of other pages (null) follow at the bottom. None covers another. */
export function placeTabs(places: (number | null)[], height: number): number[] {
  const order = places.map((place, index) => ({ place: place ?? 1, index })).toSorted((a, b) => a.place - b.place);
  const result: number[] = Array(places.length).fill(0);
  let next = 0;
  for (const { place, index } of order) {
    const elsewhere = places[index] === null;
    const at = elsewhere ? Math.max(next, Math.min(place, 0.8)) : Math.max(next, place);
    result[index] = at;
    next = at + height;
  }
  return result;
}
