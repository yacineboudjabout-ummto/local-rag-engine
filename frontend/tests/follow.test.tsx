import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useFollow } from "@/hooks/use-follow";

let start = () => {};
function Text({ content }: { content: string }) {
  const { end, follow } = useFollow(content);
  return (
    <div
      ref={() => {
        start = follow;
      }}
    >
      {content}
      <div ref={end} />
    </div>
  );
}
const moveTo = (y: number) => Object.defineProperty(window, "scrollY", { value: y, configurable: true });

describe("following a growing text", () => {
  afterEach(() => moveTo(0));

  it("does not pull a reader back who scrolled up just before new text arrived", () => {
    const scroll = vi.fn(() => moveTo(50));
    Element.prototype.scrollIntoView = scroll;
    const { rerender } = render(<Text content="a" />);
    act(() => start());
    rerender(<Text content="ab" />);
    expect(scroll).toHaveBeenCalledTimes(1);

    moveTo(0); // the browser reports a scroll only with the next frame
    rerender(<Text content="abc" />);
    expect(scroll).toHaveBeenCalledTimes(1);
    act(() => void window.dispatchEvent(new Event("scroll")));
    rerender(<Text content="abcd" />);
    expect(scroll).toHaveBeenCalledTimes(1);
  });
});
