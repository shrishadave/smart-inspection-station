import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/**
 * Our design system adds named font sizes (`text-micro` ... `text-display`) via
 * Tailwind v4 `--text-*` theme tokens. tailwind-merge does not know them, so by
 * default it files them under the text-COLOR group and happily deletes a real
 * colour class: `cn("text-pass", "text-mini")` would collapse to `text-mini`.
 * Registering them as font sizes keeps colour and size independent.
 */
export const FONT_SIZES = [
  "micro",
  "mini",
  "caption",
  "body",
  "title",
  "heading",
  "metric",
  "display",
] as const;

const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      "font-size": [{ text: [...FONT_SIZES] }],
    },
  },
});

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
