// Putting the app on the home screen: a browser that can offers it through an event, and an iPhone or iPad offers
// nothing, so there the app says how it is done. Turned down, it is not asked again for a week. This module listens
// from the first page on, as the browser makes its offer once.

import { useSyncExternalStore } from "react";

type Offer = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: "accepted" | "dismissed" }> };

const DISMISSED_AT = "install-dismissed-at";
const WEEK_MS = 7 * 24 * 60 * 60 * 1000;

let offer: Offer | null = null;
let installed = false;
const watchers = new Set<() => void>();
const changed = () => watchers.forEach((watcher) => watcher());

if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault(); // the offer is the app's to show
    offer = event as Offer;
    changed();
  });
  window.addEventListener("appinstalled", () => {
    localStorage.removeItem(DISMISSED_AT);
    offer = null;
    installed = true;
    changed();
  });
}

/** Opened from the home screen already. */
function standalone() {
  return matchMedia("(display-mode: standalone)").matches || (navigator as { standalone?: boolean }).standalone === true;
}

function iPhoneOrPad() {
  const { maxTouchPoints, platform, userAgent } = navigator;
  // An iPad says it is a Mac, and a Mac has no touch.
  return /iPad|iPhone|iPod/.test(`${platform} ${userAgent}`) || (platform === "MacIntel" && maxTouchPoints > 1);
}

function kind(): "offer" | "hint" | null {
  if (installed || standalone() || Date.now() - Number(localStorage.getItem(DISMISSED_AT)) < WEEK_MS) return null;
  if (offer) return "offer";
  return iPhoneOrPad() ? "hint" : null;
}

function watch(watcher: () => void) {
  watchers.add(watcher);
  return () => void watchers.delete(watcher);
}

function dismiss() {
  localStorage.setItem(DISMISSED_AT, String(Date.now()));
  offer = null;
  changed();
}

async function install() {
  const made = offer;
  if (!made) return;
  offer = null;
  changed();
  await made.prompt();
  if ((await made.userChoice).outcome !== "accepted") return dismiss();
  localStorage.removeItem(DISMISSED_AT);
  installed = true;
  changed();
}

export function useInstall() {
  return { kind: useSyncExternalStore(watch, kind, () => null), install, dismiss };
}
