// Logo typographique « DocSoins » : Poppins 700, « Doc » bleu nuit + « Soins » bleu roi ; sur fond sombre : blanc + bleu clair.
export const DOCSOINS_DARK = { docColor: "#FFFFFF", soinsColor: "#7FA6F0" };

export function DocSoinsLogo({ size = 32, docColor = "#0B3A5C", soinsColor = "#1F5FD1", testId = "docsoins-logo" }) {
  return (
    <span role="img" aria-label="DocSoins" data-testid={testId}
      style={{ fontFamily: "'Poppins', sans-serif", fontWeight: 700, fontSize: size, letterSpacing: "-0.03em", lineHeight: 1, whiteSpace: "nowrap" }}>
      <span style={{ color: docColor }}>Doc</span><span style={{ color: soinsColor }}>Soins</span>
    </span>
  );
}
