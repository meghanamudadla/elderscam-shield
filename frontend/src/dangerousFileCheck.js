// STANDALONE FILE — single responsibility: detect dangerous installer files.
//
// WHY THIS EXISTS AS A SEPARATE FILE:
// This check was accidentally deleted 3 times when it lived as inline code
// inside App.jsx during full-file rewrites. It now lives here specifically
// so future rewrites of App.jsx cannot silently remove it — App.jsx only
// IMPORTS this function; it does not contain this logic directly.
//
// DO NOT move this logic back into App.jsx. If App.jsx is being rewritten,
// keep the import statement at the top. The logic stays here.

export const DANGEROUS_EXTENSIONS = [
  ".apk",   // Android app installer — classic malware delivery vector
  ".apks",  // Android app bundle
  ".aab",   // Android app bundle
  ".xapk",  // Android app bundle
  ".exe",   // Windows executable
  ".msi",   // Windows installer
  ".bat",   // Windows batch script
  ".cmd",   // Windows command script
  ".com",   // DOS executable
  ".scr",   // Windows screensaver executable
  ".vbs",   // VBScript
  ".vbe",   // Encoded VBScript
  ".js",    // JavaScript file that may execute through Windows Script Host
  ".jse",   // Encoded JavaScript
  ".ps1",   // PowerShell script
  ".psm1",  // PowerShell module
  ".sh",    // Unix shell script
  ".bash",  // Bash script
  ".jar",   // Java archive executable
  ".dll",   // Windows library
  ".cpl",   // Windows control panel module
  ".hta",   // HTML application
  ".lnk",   // Windows shortcut
  ".reg",   // Windows registry file
  ".dmg",   // macOS disk image
  ".pkg",   // macOS installer package
  ".app",   // macOS application bundle
  ".deb",   // Debian package
  ".rpm",   // RPM package
  ".zip",   // Compressed archive that may contain installers
  ".rar",   // Compressed archive that may contain installers
  ".7z",    // Compressed archive that may contain installers
  ".iso",   // Disk image that may contain installers
  ".img",   // Disk image that may contain installers
];

/**
 * Returns true if the given filename has a dangerous installer extension.
 * This is a deterministic filename check — it is NOT content analysis.
 * @param {string} filename
 * @returns {boolean}
 */
export function checkDangerousFile(filename) {
  if (!filename) return false;
  const lower = filename.toLowerCase();
  return DANGEROUS_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

/**
 * Returns a verdict object for a dangerous installer file, formatted the same
 * way as the /analyze backend response so the existing result card renders it.
 * @param {string} lang  "en" or "te"
 * @returns {object}
 */
export function buildDangerousFileVerdict(lang, filename = "") {
  const lowerFilename = filename.toLowerCase();
  const extension = DANGEROUS_EXTENSIONS.find((ext) => lowerFilename.endsWith(ext));
  const fileDescription = extension
    ? lang === "te"
      ? `${extension}తో ముగిసే ఫైల్`
      : `A file ending in ${extension}`
    : lang === "te"
      ? "ఈ ఫైల్"
      : "This file";

  return {
    verdict: "scam",
    confidence: 98,
    reasoning:
      lang === "te"
        ? `${fileDescription}లో హానికరమైన సాఫ్ట్‌వేర్ ఉండవచ్చు. చాట్‌లో ఊహించకుండా వచ్చిన ఫైల్ మీ సమాచారాన్ని దొంగిలించవచ్చు లేదా ఫోన్‌పై నియంత్రణ పొందవచ్చు. దీన్ని తెరవకండి; నమ్మకమైన మార్గంలో పంపినవారిని ధృవీకరించండి.`
        : `${fileDescription} can contain harmful software. A file sent unexpectedly in chat may steal information or take control of your device. Do not open it; verify it with the sender through a trusted channel.`,
    red_flags:
      lang === "te"
        ? [`చాట్‌లో నేరుగా పంపిన ${extension || "అనుమానాస్పద"} ఫైల్`, "నమ్మకమైన మార్గంలో ధృవీకరించని ఫైల్"]
        : [`${extension || "Potentially unsafe"} file shared directly in chat`, "File not verified through a trusted source"],
    advice:
      lang === "te"
        ? ["దీన్ని తెరవకండి లేదా ఇన్‌స్టాల్ చేయకండి", "మీరు ఆశించని ఫైల్ అయితే దాన్ని తొలగించండి"]
        : ["Do not open or install it", "Delete it if you were not expecting this file"],
  };
}
