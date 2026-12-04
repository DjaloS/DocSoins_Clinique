import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";

const SITE_KEY = process.env.REACT_APP_CLOUDFLARE_TURNSTILE_SITE_KEY;
const SRC = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
let loader;

const loadScript = () => {
  if (window.turnstile) return Promise.resolve();
  loader = loader || new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = SRC; s.async = true; s.onload = resolve; s.onerror = reject;
    document.head.appendChild(s);
  });
  return loader;
};

// Widget anti-bot ; le jeton est à usage unique : appeler reset() après chaque envoi.
export const Turnstile = forwardRef(({ onToken, testId = "turnstile-widget" }, ref) => {
  const box = useRef(null);
  const widget = useRef(null);

  useImperativeHandle(ref, () => ({
    reset: () => { onToken(""); if (widget.current !== null) window.turnstile?.reset(widget.current); },
  }));

  useEffect(() => {
    let alive = true;
    loadScript().then(() => {
      if (!alive || !box.current) return;
      widget.current = window.turnstile.render(box.current, {
        sitekey: SITE_KEY, language: "fr", theme: "light", size: "flexible",
        callback: onToken, "expired-callback": () => onToken(""), "error-callback": () => onToken(""),
      });
    }).catch(() => onToken(""));
    return () => { alive = false; if (widget.current !== null) window.turnstile?.remove(widget.current); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return <div ref={box} className="min-h-[65px] w-full" data-testid={testId} />;
});
