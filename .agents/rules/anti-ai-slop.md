---
trigger: always_on
description: Strictly bans generic AI-slop UI patterns and enforces editorial typography, asymmetric composition, tactile surfaces, and purposeful motion across all frontend and UI work.
---

# Anti-AI-Slop UI & Visual Design Rule

All frontend, UI, component, and styling work in this workspace MUST reject generic AI-generated template aesthetics and adhere strictly to intentional, editorial craftsmanship.

## 1. Strictly Banned Patterns (Never Use)
- **Purple-blue gradients**: Never use purple-to-blue, indigo-to-violet, or cyan-to-magenta gradients (`linear-gradient` / `radial-gradient` / `from-indigo-* to-purple-*`, `#6366f1`–`#8b5cf6` hero washes, or gradient-clipped hero headings).
- **Centered 3-column feature grids**: Never default to symmetric, center-aligned 3-column icon-plus-title-plus-paragraph feature cards.
- **Generic default sans-serif stacks**: Never use `Inter`, `Roboto`, `Open Sans`, or unstyled system-UI defaults for primary display or body typography.
- **Generic Lucide icon badges**: Never place small Lucide/feather icons inside pastel/tinted rounded-square or circular pill badges as decorative card headers.
- **Glowing neon borders & AI dark-glass clichés**: Never use `box-shadow` neon glows, pulsing gradient borders, cyber-cyan/magenta strokes, or gratuitous frosted-glass floating cards over dark void backgrounds.

## 2. Mandatory Design Standards (Always Enforce)
- **Editorial Typography & Pairings**:
  - Pair a high-contrast editorial serif or expressive display typeface (e.g., *Instrument Serif*, *Playfair Display*, *Fraunces*, *Cormorant Garamond*, *Syne*, *Space Grotesk* or *Cabinet Grotesk*) with a crisp, intentional humanist/grotesque or monospace body & technical pairing (e.g., *Plus Jakarta Sans*, *DM Sans*, *IBM Plex Sans*, *JetBrains Mono*).
  - Establish clear typographic hierarchy using tight display tracking, deliberate scale jumps, italic/roman contrast, and restrained line lengths (`55ch–70ch` for prose).
- **Asymmetric Layouts & Generous Whitespace**:
  - Prefer editorial asymmetry (e.g., `7/5`, `8/4`, offset sticky rails, staggered baselines, split-bleed imagery, or numbered architectural indices) over rigid centered symmetry.
  - Give primary focal elements room to breathe with generous outer margins, open negative space, and deliberate structural grid lines (`1px` hairline rules) instead of nested box-inside-box clutter.
- **Tactile Surface Textures**:
  - Use grounded, physical material palettes (warm alabaster, limestone, raw linen, matte charcoal, oxidized bronze, forest slate, terracotta) paired with subtle tactile cues: fine SVG noise/paper grain overlays, crisp hairline borders, warm layered shadows, or subtle stone/wood/fabric surface contrast.
- **Purposeful GSAP or Framer Motion Transitions**:
  - Choreograph meaningful entrance, scroll-linked, or state transitions using **GSAP** (e.g., `gsap.from` / `ScrollTrigger` timelines with `power3.out` / `expo.out`) or **Framer Motion** (`motion` / `AnimatePresence` / shared `layoutId` transitions).
  - Motion must clarify spatial hierarchy and user state changes (staggered editorial reveals, smooth panel/drawer glides, tactile micro-presses) — never jittery bounce loops or idle floating animations.

## 3. Pre-Delivery Self-Check
Before finalizing any UI code, verify:
1. Zero occurrences of `Inter` or `Roboto` in CSS/font configs.
2. Zero purple-blue gradients, neon border glows, or pastel icon-badge 3-column grids.
3. Distinct display/body font pairing loaded and applied.
4. Asymmetric visual rhythm, tactile surface treatment, and intentional GSAP or Framer Motion choreography present.
