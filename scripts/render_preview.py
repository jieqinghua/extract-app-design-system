#!/usr/bin/env python3
"""Render a Chinese-first, evidence-backed design-system preview."""

from __future__ import annotations

import argparse
import html
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import quote


STYLES = """
:root { color-scheme: light; --ink:#182230; --muted:#667085; --line:#eaecf0; --panel:#fff; --canvas:#f8f9fa; --viewer:#475467; --focus:#0b6bcb; }
* { box-sizing:border-box; }
html { background:var(--canvas); }
body { margin:0; color:var(--ink); font:14px/1.55 ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
main { width:min(1180px,calc(100% - 40px)); margin:32px auto 64px; }
header { display:flex; justify-content:space-between; gap:24px; align-items:flex-start; margin-bottom:28px; }
.header-actions { display:flex; align-items:center; gap:10px; }
h1,h2,h3 { margin:0; letter-spacing:-.02em; } h1 { font-size:clamp(28px,5vw,46px); line-height:1.08; } h2 { font-size:20px; margin-bottom:14px; }
p { margin:6px 0; color:var(--muted); }
.type-meta { margin-top:2px; color:var(--muted); font-size:12px; }
.eyebrow { margin:0 0 8px; color:var(--viewer); font-size:11px; font-weight:750; letter-spacing:.12em; text-transform:uppercase; }
.status,.badge { display:inline-flex; align-items:center; border:1px solid var(--line); border-radius:999px; white-space:nowrap; font-weight:700; }
.status { padding:6px 12px; background:var(--panel); }
.status[data-status="confirmed"] { color:#027a48; background:#ecfdf3; border-color:#abefc6; }
.status[data-status="draft"] { color:#b54708; background:#fffaeb; border-color:#fedf89; }
.badge { padding:2px 7px; font-size:11px; background:#f2f4f7; color:#475467; }
.badge[data-evidence="confirmed"] { background:#ecfdf3; color:#027a48; border-color:#abefc6; }
.badge[data-evidence="measured"] { background:#eef4ff; color:#3538cd; border-color:#c7d7fe; }
.badge[data-evidence="inferred"] { background:#f4f3ff; color:#5925dc; border-color:#d9d6fe; }
.badge[data-evidence="unknown"] { background:#fef3f2; color:#b42318; border-color:#fecdca; }
.locale-toggle { display:inline-flex; padding:3px; border:1px solid var(--line); border-radius:10px; background:var(--panel); }
.locale-toggle button { border:0; border-radius:7px; padding:5px 9px; color:var(--muted); background:transparent; cursor:pointer; }
.locale-toggle button[aria-pressed="true"] { color:var(--ink); background:#eaecf0; font-weight:700; }
section { margin-top:32px; }
.section-panel { position:relative; padding:22px; border-radius:20px; background:var(--panel); box-shadow:0 1px 2px rgba(16,24,40,.04),0 8px 24px rgba(16,24,40,.025); }
.grid,.component-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:0; }
.component-grid { grid-template-columns:1fr; }
.card { position:relative; min-width:0; padding:16px; background:transparent; }
.card:hover,.card:focus-within { z-index:5; }
.token-grid > .card,.prose-grid > .card,.component-grid > .card { border-top:1px solid var(--line); }
.token-grid > .card:nth-child(-n+4),.prose-grid > .card:nth-child(-n+4),.component-grid > .card:first-child { border-top:0; }
.card-flat { box-shadow:none; }
.token { display:flex; align-items:center; justify-content:space-between; gap:12px; }
.value { color:var(--muted); font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; overflow-wrap:anywhere; }
.swatch { height:74px; border-radius:12px; margin-bottom:12px; box-shadow:inset 0 0 0 1px rgba(0,0,0,.07); }
.spacing-table { width:100%; }
.spacing-header,.spacing-row { display:grid; grid-template-columns:minmax(150px,220px) 72px minmax(120px,1fr) 110px; align-items:center; gap:16px; }
.spacing-header { padding:0 0 9px; color:var(--muted); font-size:11px; font-weight:750; letter-spacing:.04em; text-transform:uppercase; border-bottom:1px solid var(--line); }
.spacing-row { padding:12px 0; border-bottom:1px solid #eef0f2; }
.spacing-row:last-child { border-bottom:0; }
.spacing-row > strong { white-space:nowrap; }
.spacing-row .value { justify-self:start; }
.spacing-row .source-evidence { justify-self:start; margin-top:0; }
.spacing-track { min-height:12px; display:flex; align-items:center; }
.bar { height:10px; min-width:2px; border-radius:999px; background:var(--viewer); }
.table-wrap { overflow-x:auto; }
.token-table { width:100%; min-width:850px; border-collapse:collapse; }
.token-table th,.token-table td { padding:12px; border-bottom:1px solid var(--line); text-align:left; vertical-align:middle; }
.token-table th { color:var(--muted); font-size:12px; font-weight:700; background:#fafafa; }
.token-table tr:last-child td { border-bottom:0; }
.type-sample { min-width:220px; color:var(--ink); }
.source-strip { display:flex; gap:12px; overflow-x:auto; padding:2px 2px 14px; scroll-snap-type:x proximity; scrollbar-gutter:stable; scrollbar-width:thin; scrollbar-color:#d7d9dd transparent; }
.source-strip::-webkit-scrollbar,.source-instance-grid::-webkit-scrollbar { height:8px; }
.source-strip::-webkit-scrollbar-track,.source-instance-grid::-webkit-scrollbar-track { background:transparent; }
.source-strip::-webkit-scrollbar-thumb,.source-instance-grid::-webkit-scrollbar-thumb { min-width:72px; border:2px solid transparent; border-radius:999px; background:#d7d9dd; background-clip:content-box; }
.source-strip::-webkit-scrollbar-thumb:hover,.source-instance-grid::-webkit-scrollbar-thumb:hover { background:#b9bdc4; background-clip:content-box; }
.source-figure { position:relative; flex:0 0 172px; margin:0; scroll-snap-align:start; }
.source-figure img { display:block; width:100%; height:auto; border-radius:12px; }
.source-duplicate-badge { position:absolute; right:8px; top:8px; padding:3px 7px; border-radius:999px; background:rgba(24,34,48,.78); color:#fff; font-size:10px; }
.source-missing { height:292px; display:grid; place-items:center; padding:12px; border:1px dashed var(--line); border-radius:12px; color:var(--muted); text-align:center; }
.meta-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:10px; margin-top:4px; }
.meta-item { padding:12px 0; background:transparent; }
.meta-item + .meta-item { border-left:1px solid var(--line); padding-left:14px; }
.meta-item strong { display:block; margin-bottom:4px; }
.source-note { margin-top:10px; padding:10px 12px; border-left:3px solid #98a2b3; background:#f9fafb; }
.source-evidence { position:relative; display:inline-block; margin-top:9px; }
.source-trigger { border:0; padding:3px 0; background:none; color:#344054; font:inherit; font-size:12px; text-decoration:underline dotted; text-underline-offset:3px; cursor:help; }
.evidence-popover { position:fixed; z-index:1000; display:none; width:min(580px,calc(100vw - 24px)); max-height:min(760px,calc(100vh - 24px)); overflow:auto; padding:10px; border:1px solid #cfd5dd; border-radius:14px; background:#fff; box-shadow:0 18px 44px rgba(16,24,40,.2); }
.evidence-popover[data-measuring="true"],.evidence-popover[data-open="true"] { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; }
.evidence-shot { margin:0; }
.evidence-image { position:relative; width:fit-content; max-width:100%; margin:0 auto; overflow:hidden; border:1px solid var(--line); border-radius:9px; background:#eef0f2; }
.evidence-image img { display:block; width:100%; height:100%; object-fit:fill; }
.evidence-highlight { position:absolute; border:2px solid var(--focus); background:rgba(11,107,203,.16); pointer-events:none; }
.source-instance-grid { display:grid; grid-auto-flow:column; grid-auto-columns:128px; justify-content:start; gap:12px; overflow-x:auto; padding:0 0 10px; scrollbar-width:thin; scrollbar-color:#d7d9dd transparent; }
.source-instance { width:128px; min-width:128px; margin:0; padding:0; border:0; background:transparent; }
.source-instance-image { position:relative; width:128px; max-width:128px; overflow:hidden; border-radius:10px; }
.source-instance-image img { display:block; width:100%; height:auto; }
.visual-stack { display:grid; gap:0; }
.visual-group { min-width:0; }
.visual-group + .visual-group { margin-top:24px; padding-top:24px; border-top:1px solid var(--line); }
.visual-group .section-subhead { padding:0 0 14px; }
.shape-grid,.elevation-grid { display:grid; grid-template-columns:repeat(auto-fill,300px); gap:24px 28px; justify-content:start; max-width:100%; }
.shape-grid > .card,.elevation-grid > .card { width:300px; padding:0; }
.isolated-specimen { width:300px; height:190px; display:grid; place-items:center; margin-top:12px; padding:0; border-radius:14px; background:linear-gradient(145deg,#f5f6f8,#eef1f4); }
.shape-surface { display:block; width:var(--shape-width,220px); height:var(--shape-height,72px); flex:none; background:#fff; border:1px solid #cfd5dd; box-shadow:inset 0 0 0 1px rgba(16,24,40,.03); }
.shape-surface[data-depth="floating"] { box-shadow:0 14px 30px rgba(16,24,40,.22); }
.shape-surface[data-depth="flat"] { box-shadow:inset 0 0 0 1px rgba(16,24,40,.09); }
.shape-key { margin-top:9px; color:var(--muted); text-align:center; font:12px/1.3 ui-monospace,SFMono-Regular,Menlo,monospace; }
.component-variant-grid { display:grid; gap:0; }
.component-variant { min-width:0; padding:18px 0; }
.component-variant:first-child { padding-top:0; }
.component-variant + .component-variant { border-top:1px solid var(--line); }
.component-variant-title { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:14px; }
.component-layout { display:grid; grid-template-columns:320px minmax(220px,.9fr) minmax(280px,1.35fr); align-items:start; gap:24px; }
.component-panel { min-width:0; }
.component-style-panel { width:320px; }
.component-view-label { margin:0 0 9px; color:var(--muted); font-size:11px; font-weight:750; letter-spacing:.06em; text-transform:uppercase; }
.component-specimen { width:320px; height:250px; display:grid; place-items:center; padding:20px; overflow:hidden; border-radius:14px; background:#f6f7f8; }
.component-specimen-empty { color:var(--muted); text-align:center; font-size:12px; }
.property-list { display:grid; gap:0; margin:0; border-top:1px solid var(--line); }
.property-list > div { display:grid; grid-template-columns:minmax(110px,.8fr) minmax(0,1.2fr); gap:12px; padding:8px 0; border-bottom:1px solid var(--line); }
.property-list dt { color:var(--muted); font:11px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace; overflow-wrap:anywhere; }
.property-list dd { margin:0; color:var(--ink); font:12px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace; overflow-wrap:anywhere; }
.component-cases-panel { min-width:0; }
.elevation-stage { width:300px; height:190px; display:grid; place-items:center; margin-top:12px; padding:0; border-radius:14px; background:linear-gradient(145deg,#f5f6f8,#eef1f4); }
.elevation-surface { width:240px; height:86px; display:grid; place-items:center; border-radius:24px; background:#fff; color:var(--viewer); font:12px/1.3 ui-monospace,SFMono-Regular,Menlo,monospace; box-shadow:0 14px 30px rgba(16,24,40,.24); }
.elevation-surface[data-depth="flat"] { box-shadow:inset 0 0 0 1px rgba(16,24,40,.09); }
.elevation-measurement { min-height:32px; margin-top:8px; color:var(--muted); font-size:11px; }
.specimen-button { min-width:148px; min-height:44px; border:0; padding:10px 18px; color:#fff; font:600 14px/1 ui-sans-serif,system-ui,sans-serif; }
.specimen-button-icon { width:44px; min-width:44px; padding:0; display:grid; place-items:center; }
.specimen-icon { display:inline-flex; align-items:center; justify-content:center; width:22px; height:22px; }
.icon-menu { flex-direction:column; gap:4px; }
.icon-menu i { display:block; width:18px; height:2px; border-radius:2px; background:currentColor; }
.icon-add { font-size:24px; font-weight:400; line-height:1; }
.icon-header-action { position:relative; width:18px; height:15px; border:2px solid currentColor; border-radius:3px; }
.icon-header-action:before { content:""; position:absolute; left:2px; bottom:-5px; width:5px; height:5px; border-left:2px solid currentColor; border-bottom:2px solid currentColor; background:#fff; transform:skew(-18deg); }
.icon-header-action:after { content:"+"; position:absolute; inset:-4px 0 0; display:grid; place-items:center; font:700 12px/1 ui-sans-serif,system-ui,sans-serif; }
.specimen-field { width:min(100%,260px); min-height:46px; display:flex; align-items:center; gap:8px; padding:0 14px; background:#fff; color:#5d6773; font-size:13px; }
.specimen-field i { width:12px; height:12px; border:2px solid currentColor; border-radius:50%; }
.specimen-group { width:100%; display:grid; align-items:end; padding:6px 2px; }
.specimen-group[data-structure="label-only"] { width:100%; min-height:40px; padding:3px; gap:3px; align-items:stretch; }
.specimen-group[data-structure="label-only"] .specimen-item { min-width:0; min-height:34px; display:flex; align-items:center; justify-content:center; padding:0 4px; border-radius:var(--specimen-radius); color:var(--specimen-inactive); }
.specimen-group[data-structure="label-only"] .specimen-item span { min-width:0; overflow:hidden; text-overflow:ellipsis; font-size:10px; }
.specimen-group[data-item-count="6"][data-structure="label-only"] { gap:1px; }
.specimen-group[data-item-count="6"][data-structure="label-only"] .specimen-item { padding:0 1px; }
.specimen-group[data-item-count="6"][data-structure="label-only"] .specimen-item span { overflow:visible; text-overflow:clip; font-size:9px; letter-spacing:-.04em; }
.specimen-group[data-structure="icon-label"] .specimen-item,.specimen-group[data-structure="icon-only"] .specimen-item { grid-template-rows:18px auto; }
.specimen-item { position:relative; display:grid; justify-items:center; gap:5px; min-height:42px; }
.specimen-item i { width:16px; height:16px; border-radius:5px; background:#c7cbd0; }.specimen-item span { color:#7a8189; font-size:11px; line-height:1; white-space:nowrap; }.specimen-item.is-active i { background:var(--specimen-accent); }.specimen-item.is-active span { color:var(--specimen-accent); font-weight:var(--specimen-active-weight,inherit); }.specimen-item.is-active[data-active-treatment="underline"]:after { content:""; position:absolute; bottom:0; width:30px; height:2px; border-radius:2px; background:var(--specimen-accent); }.specimen-item.is-active[data-active-treatment="fill"] { background:var(--specimen-active-bg); border-radius:var(--specimen-radius); }.specimen-item.is-active[data-active-treatment="border"] { background:var(--specimen-active-bg); border:var(--specimen-active-border-width) solid var(--specimen-active-border); border-radius:var(--specimen-radius); }
.specimen-chip-group { width:100%; display:flex; flex-wrap:wrap; gap:var(--chip-gap,8px); }.specimen-chip-group[data-layout="row"],.specimen-chip-group[data-layout="scroll"] { flex-wrap:nowrap; overflow:hidden; }.specimen-chip { flex:none; min-width:0; min-height:38px; display:grid; place-items:center; padding:0 var(--chip-padding,12px); border:2px solid transparent; border-radius:var(--chip-radius); background:var(--chip-inactive-bg); color:var(--chip-inactive-color); font:600 10px/1.2 ui-sans-serif,system-ui,sans-serif; text-align:center; }.specimen-chip.is-active[data-active-treatment="border"] { border-color:var(--chip-active-border); background:var(--chip-active-bg); color:var(--chip-active-color); }.specimen-chip.is-active[data-active-treatment="fill"] { background:var(--chip-active-bg); color:var(--chip-active-color); }.specimen-chip.is-active[data-active-treatment="underline"] { text-decoration:underline 2px solid currentColor; text-underline-offset:5px; }
.specimen-card { width:min(100%,240px); overflow:hidden; background:#fff; }.specimen-card-media { height:90px; background:#d9dde2; }.specimen-card-copy { display:grid; gap:7px; padding:12px; }.specimen-card-copy i { display:block; height:7px; border-radius:6px; background:#c9ced4; }.specimen-card-copy i:last-child { width:60%; }
.specimen-sheet { width:min(100%,250px); align-self:end; padding:12px; background:#fff; }.specimen-sheet:before { content:""; display:block; width:34px; height:3px; margin:0 auto 14px; border-radius:3px; background:#c5c7ca; }.specimen-sheet i { display:block; height:26px; margin:8px 0; border-radius:9px; background:#e7eaed; }
.specimen-sheet-stage { align-self:end; width:100%; height:100%; display:grid; align-items:end; padding:14px; background:rgba(24,34,48,.32); }.specimen-sheet-frame { width:100%; padding:12px 12px 10px; background:#fff; }.specimen-sheet-header { display:grid; grid-template-columns:24px 1fr 24px; align-items:center; min-height:28px; }.specimen-sheet-title { color:#141414; text-align:center; line-height:1.2; }.specimen-sheet-close { width:22px; height:22px; padding:0; border:0; background:transparent; color:#141414; font:24px/18px ui-sans-serif,system-ui,sans-serif; }.specimen-sheet-rows { display:grid; gap:7px; margin:10px 0; }.specimen-sheet-choice-row,.specimen-sheet-ratio-row { display:grid; gap:5px; }.specimen-sheet-choice-row { grid-template-columns:repeat(2,minmax(0,1fr)); }.specimen-sheet-ratio-row { grid-template-columns:repeat(5,minmax(0,1fr)); }.specimen-sheet-choice,.specimen-sheet-ratio { min-height:32px; display:grid; place-items:center; border:2px solid transparent; background:#f4f4f4; color:#141414; font:600 10px/1 ui-sans-serif,system-ui,sans-serif; }.specimen-sheet-ratio { min-height:42px; gap:3px; padding:4px 1px; }.specimen-sheet-ratio i { width:12px; height:12px; border:1.5px solid currentColor; border-radius:3px; }.specimen-sheet-choice.is-active,.specimen-sheet-ratio.is-active { border-color:#141414; background:#fff; }.specimen-sheet-outline { width:42%; height:28px; border:1.5px solid #141414; border-radius:8px; background:#fff; color:#141414; font:600 10px/1 ui-sans-serif,system-ui,sans-serif; }.specimen-sheet-action { width:100%; height:32px; margin-top:8px; border:0; color:#fff; font:600 11px/1 ui-sans-serif,system-ui,sans-serif; }
.specimen-sheet-grabber { display:block; width:36px; height:4px; margin:0 auto 10px; border-radius:3px; background:var(--grabber,#d0d4d9); }.specimen-sheet-radio-row { display:flex; align-items:center; justify-content:space-between; min-height:30px; padding:0 2px; border-bottom:1px solid #eef0f2; font-size:12px; color:#141414; }.specimen-sheet-radio-row i { width:14px; height:14px; border-radius:50%; border:2px solid #d0d4d9; }.specimen-sheet-radio-row.is-active i { border:5px solid var(--radio-accent,#141414); }
.specimen-field.has-border { border:var(--field-border-width,1px) solid var(--field-border,#d0d4d9); }.specimen-field.no-icon i { display:none; }
.specimen-icon-button { width:44px; height:44px; border:0; color:#fff; font-size:20px; }
.preview-key { margin-top:9px; font-size:12px; color:var(--muted); text-align:center; }
.issue-list { margin:0; padding-left:18px; color:var(--muted); } .issue-list li { margin:8px 0; }
.prose-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:0; }
.section-subhead { margin:0; padding:0 16px 10px; color:var(--muted); font-size:12px; font-weight:750; letter-spacing:.04em; text-transform:uppercase; }
.prose-card h3 { margin-bottom:6px; font-size:15px; }
.prose-card .state { color:var(--viewer); font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:11px; }
code { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.9em; }
[data-locale] { display:none; } html[lang="zh-CN"] [data-locale="zh-CN"],html[lang="en"] [data-locale="en"] { display:inline; }
@media (max-width:900px) { .component-layout { grid-template-columns:320px minmax(0,1fr); } .component-cases-panel { grid-column:1/-1; } }
@media (max-width:640px) { main { width:min(100% - 24px,1180px); margin-top:20px; } header { display:block; } .header-actions { margin-top:14px; } .section-panel { padding:16px; border-radius:16px; } .source-figure { flex-basis:150px; } .source-missing { height:255px; } .spacing-header { display:none; } .spacing-row { grid-template-columns:minmax(0,1fr) 64px; gap:8px 12px; } .spacing-row .spacing-track { grid-column:1/-1; } .spacing-row .source-evidence { grid-column:1/-1; margin-top:0; } .shape-grid,.elevation-grid { grid-template-columns:300px; justify-content:start; } .component-layout { grid-template-columns:1fr; } .component-style-panel,.component-specimen { width:100%; max-width:320px; } .component-cases-panel { grid-column:auto; } .component-grid { grid-template-columns:1fr; } .meta-item + .meta-item { border-left:0; border-top:1px solid var(--line); padding-left:0; } }
"""

SCRIPT = """
<script>
(() => {
  const supported = ['zh-CN','en'];
  const buttons = [...document.querySelectorAll('[data-set-locale]')];
  function setLocale(locale) {
    if (!supported.includes(locale)) locale = 'zh-CN';
    document.documentElement.lang = locale;
    buttons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.setLocale === locale)));
    try { localStorage.setItem('design-preview-locale', locale); } catch (_) {}
  }
  buttons.forEach(b => b.addEventListener('click', () => setLocale(b.dataset.setLocale)));
  let saved = null; try { saved = localStorage.getItem('design-preview-locale'); } catch (_) {}
  setLocale(saved || document.documentElement.lang || 'zh-CN');

  const edge = 12;
  function fitEvidenceImages(popover) {
    const maxHeight = Math.max(240, Math.min(620, window.innerHeight - edge * 2));
    [...popover.querySelectorAll('.evidence-image')].forEach((image) => {
      const width = Number(image.dataset.naturalWidth);
      const height = Number(image.dataset.naturalHeight);
      if (!width || !height) return;
      const shot = image.closest('.evidence-shot');
      const availableWidth = Math.max(120, (shot ? shot.getBoundingClientRect().width : popover.clientWidth) - 2);
      const scale = Math.min(availableWidth / width, maxHeight / height);
      image.style.width = `${Math.max(1, Math.floor(width * scale))}px`;
      image.style.height = `${Math.max(1, Math.floor(height * scale))}px`;
      image.style.aspectRatio = `${width}/${height}`;
    });
  }
  function placeEvidencePopover(evidence) {
    const trigger = evidence.querySelector('.source-trigger');
    const popover = evidence.querySelector('.evidence-popover');
    if (!trigger || !popover) return;
    popover.dataset.measuring = 'true';
    popover.style.visibility = 'hidden';
    const triggerRect = trigger.getBoundingClientRect();
    const width = Math.min(580, window.innerWidth - edge * 2);
    popover.style.width = `${width}px`;
    fitEvidenceImages(popover);
    let popoverRect = popover.getBoundingClientRect();
    const height = Math.min(popoverRect.height, window.innerHeight - edge * 2);
    let left = Math.max(edge, Math.min(triggerRect.left, window.innerWidth - width - edge));
    let top = triggerRect.bottom + 8;
    if (top + height > window.innerHeight - edge) top = triggerRect.top - height - 8;
    top = Math.max(edge, Math.min(top, window.innerHeight - height - edge));
    popover.style.width = `${width}px`;
    popover.style.left = `${left}px`;
    popover.style.top = `${top}px`;
    fitEvidenceImages(popover);
    popoverRect = popover.getBoundingClientRect();
    if (popoverRect.bottom > window.innerHeight - edge) {
      popover.style.top = `${Math.max(edge, window.innerHeight - edge - popoverRect.height)}px`;
    }
    popover.style.visibility = '';
    delete popover.dataset.measuring;
    popover.dataset.open = 'true';
  }
  function closeEvidencePopover(evidence) {
    const popover = evidence.querySelector('.evidence-popover');
    if (popover) delete popover.dataset.open;
  }
  const evidenceItems = [...document.querySelectorAll('.source-evidence')];
  evidenceItems.forEach((evidence) => {
    evidence.addEventListener('pointerenter', () => placeEvidencePopover(evidence));
    evidence.addEventListener('focusin', () => placeEvidencePopover(evidence));
    evidence.addEventListener('pointerleave', () => closeEvidencePopover(evidence));
    evidence.addEventListener('focusout', () => requestAnimationFrame(() => {
      if (!evidence.contains(document.activeElement)) closeEvidencePopover(evidence);
    }));
  });
  function repositionVisibleEvidence() {
    evidenceItems.forEach((evidence) => {
      const popover = evidence.querySelector('.evidence-popover');
      if (popover && popover.dataset.open === 'true') placeEvidencePopover(evidence);
    });
  }
  window.addEventListener('resize', repositionVisibleEvidence);
  window.addEventListener('scroll', repositionVisibleEvidence, true);
})();
</script>
"""

TYPE_STYLE_MAP = {"fontFamily":"font-family","fontSize":"font-size","fontWeight":"font-weight","lineHeight":"line-height","letterSpacing":"letter-spacing"}
SUPPORTED_COMPONENTS = {"button","search","input","tab","card","icon-button","navigation","sheet"}
META_LABELS = {
    "appName": {"zh-CN":"App 名称","en":"App name"}, "platform": {"zh-CN":"平台","en":"Platform"},
    "theme": {"zh-CN":"主题","en":"Theme"}, "deviceScale": {"zh-CN":"设备倍率","en":"Device scale"},
    "captureSource": {"zh-CN":"截图来源","en":"Capture source"},
}


def esc(value: Any) -> str: return html.escape(str(value), quote=True)


def localized(value: Any, locale: str, fallback: str = "") -> str:
    if isinstance(value, dict):
        selected = value.get(locale) or value.get("zh-CN") or value.get("en")
        return str(selected if selected is not None else fallback)
    return fallback if value is None else str(value)


def bilingual(value: Any, fallback: str = "") -> str:
    zh = localized(value, "zh-CN", fallback); en = localized(value, "en", zh)
    return f'<span data-locale="zh-CN">{esc(zh)}</span><span data-locale="en">{esc(en)}</span>'


def ui(zh: str, en: str) -> str: return bilingual({"zh-CN":zh,"en":en})


def preview_styles() -> str:
    return STYLES


def safe_css(value: Any, fallback: str = "initial") -> str:
    text = str(value).strip()
    return text if re.fullmatch(r"[A-Za-z0-9#(),.%+\-\s/'\"]+", text) else fallback


def token_items(group: Any) -> list[tuple[str, dict]]:
    return [(str(k),v) for k,v in group.items() if isinstance(v,dict)] if isinstance(group,dict) else []


def evidence_badge(item: Any) -> str:
    evidence = item.get("evidence","unknown") if isinstance(item,dict) else "unknown"
    labels = {"measured":{"zh-CN":"测量","en":"measured"},"inferred":{"zh-CN":"推断","en":"inferred"},"confirmed":{"zh-CN":"已确认","en":"confirmed"},"unknown":{"zh-CN":"未知","en":"unknown"}}
    return f'<span class="badge" data-evidence="{esc(evidence)}">{bilingual(labels.get(evidence,labels["unknown"]))}</span>'


def measurement_summary(item: Any) -> str:
    # Measurement metadata belongs to the canonical package, not the user-facing Preview.
    return ""


def type_details(item: dict) -> str:
    """Weight, line height and usage under the size, only when they were measured."""
    parts = []
    if item.get("fontWeight") not in (None, "unknown"):
        parts.append(f'{ui("字重","Weight")} {esc(item["fontWeight"])}')
    if item.get("lineHeight") not in (None, "unknown"):
        parts.append(f'{ui("行高","Line height")} {esc(item["lineHeight"])}')
    roles = item.get("roles") if isinstance(item.get("roles"), list) else []
    if roles:
        parts.append(f'{ui("用于","Used for")} {esc(", ".join(str(r) for r in roles))}')
    return "".join(f'<div class="type-meta">{part}</div>' for part in parts)


def rounded_dimension(value: Any) -> str:
    """Format user-facing px values as whole pixels without changing evidence."""
    text = str(value).strip()
    match = re.fullmatch(r"(-?)([0-9]+(?:\.[0-9]+)?)px", text)
    if not match:
        return text
    try:
        number = Decimal(f"{match.group(1)}{match.group(2)}").quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return text
    return f"{number}px"


def principle_title(item: dict) -> Any:
    return item.get("title") or item.get("id") or "principle"


def principle_summary(item: dict) -> Any:
    return item.get("statement") or item.get("summary") or {"zh-CN": "截图中未观察到。", "en": "Not observed in the supplied screenshots."}


def documentation_card(title: Any, item: Any, path: str, observations: dict[str,dict] | None = None, asset_urls: dict[str,str] | None = None, dimensions: dict[str, tuple[int, int]] | None = None) -> str:
    if isinstance(item, dict):
        status = str(item.get("status", "unknown"))
        summary = item.get("summary", {"zh-CN":"截图中未观察到。","en":"Not observed in the supplied screenshots."})
    else:
        status = "unknown"
        summary = item if item else {"zh-CN":"截图中未观察到。","en":"Not observed in the supplied screenshots."}
    sources = evidence_sources(item, observations or {}, asset_urls or {}, "doc-" + path, dimensions or {}) if isinstance(item, dict) else ""
    return f'<article class="card prose-card" data-design-path="{esc(path)}"><h3>{bilingual(title)}</h3><div class="state">{esc(status)}</div><p>{bilingual(summary)}</p>{sources}</article>'


def get_path(data: dict, path: str) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current,dict) or part not in current: return None
        current = current[part]
    return current


def resolve_value(data: dict, value: Any) -> Any:
    if not isinstance(value,str): return value
    match = re.fullmatch(r"\{([^{}]+)\}",value.strip())
    if not match: return value
    target = get_path(data,match.group(1))
    return target["value"] if isinstance(target,dict) and "value" in target else value


def prepare_source_assets(data: dict, source_dir: Path | None, output: Path) -> dict[str,str]:
    if source_dir is None: return {}
    assets = output.parent / "design-preview-assets"
    assets.mkdir(parents=True,exist_ok=True)
    mapping: dict[str,str] = {}
    images = data.get("source",{}).get("images",[]) if isinstance(data.get("source"),dict) else []
    for item in images:
        filename = item.get("file") if isinstance(item,dict) else str(item)
        if not filename: continue
        relative = Path(filename)
        if relative.is_absolute() or ".." in relative.parts:
            continue
        source = source_dir / relative
        if not source.is_file(): continue
        target = assets / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.resolve() != target.resolve():
            shutil.copy2(source,target)
        mapping[filename] = f"design-preview-assets/{quote(relative.as_posix())}"
    return mapping


def image_dimensions(data: dict) -> dict[str, tuple[int, int]]:
    source = data.get("source", {}) if isinstance(data.get("source"), dict) else {}
    images = source.get("images", []) if isinstance(source.get("images"), list) else []
    dimensions: dict[str, tuple[int, int]] = {}
    for item in images:
        if not isinstance(item, dict) or not item.get("file"):
            continue
        width, height = item.get("width"), item.get("height")
        if isinstance(width, (int, float)) and isinstance(height, (int, float)) and width > 0 and height > 0:
            dimensions[str(item["file"])] = (int(width), int(height))
    return dimensions


def evidence_records(item: dict, observations: dict[str,dict]) -> list[dict]:
    refs = item.get("evidenceRefs",[]) if isinstance(item.get("evidenceRefs"),list) else []
    records = [observations[str(ref)] for ref in refs if str(ref) in observations and observations[str(ref)].get("included")]
    if not records and isinstance(item.get("sources"),list):
        records = [{"file":str(file),"bounds":{"x":0,"y":0,"width":1,"height":1}} for file in item["sources"]]
    return records


def evidence_image(record: dict, asset_urls: dict[str,str], dimensions: dict[str, tuple[int, int]], image_class: str = "evidence-image") -> str:
    filename = str(record.get("file", "unknown"))
    bounds = record.get("bounds", {}) if isinstance(record.get("bounds"), dict) else {}
    x=float(bounds.get("x",0))*100; y=float(bounds.get("y",0))*100; w=float(bounds.get("width",1))*100; h=float(bounds.get("height",1))*100
    url = asset_urls.get(filename)
    if not url:
        return f'<div class="source-missing">{ui("来源图未复制到预览", "Source image unavailable in preview")}</div>'
    ratio = ""
    dimensions_attrs = ""
    if filename in dimensions:
        width, height = dimensions[filename]
        ratio = f' style="aspect-ratio:{width}/{height}"'
        dimensions_attrs = f' data-natural-width="{width}" data-natural-height="{height}"'
    return f'<div class="{image_class}"{ratio}{dimensions_attrs}><img src="{esc(url)}" alt="{esc(filename)}"><span class="evidence-highlight" style="left:{x:.3f}%;top:{y:.3f}%;width:{w:.3f}%;height:{h:.3f}%"></span></div>'


def evidence_sources(item: dict, observations: dict[str,dict], asset_urls: dict[str,str], evidence_id: str = "", dimensions: dict[str, tuple[int, int]] | None = None) -> str:
    records = evidence_records(item, observations)
    if not records: return ""
    dimensions = dimensions or {}
    shots = [f'<figure class="evidence-shot">{evidence_image(record, asset_urls, dimensions)}</figure>' for record in records[:6]]
    files = list(dict.fromkeys(str(record.get("file","unknown")) for record in records))
    trigger_id = re.sub(r"[^A-Za-z0-9_-]+","-",evidence_id) or "evidence"
    return f'<div class="source-evidence"><button type="button" class="source-trigger" data-evidence-trigger="{esc(trigger_id)}">{ui("查看来源", "View sources")} · {len(files)}</button><div class="evidence-popover" role="tooltip">{"".join(shots)}</div></div>'


def ordinal_label(index: int) -> str:
    chinese = ["一", "二", "三", "四", "五", "六"][index] if 0 <= index < 6 else str(index + 1)
    return bilingual({"zh-CN": f"选项{chinese}", "en": f"Item {index + 1}"})


def component_properties(item: dict) -> dict:
    if isinstance(item.get("properties"),dict): return item["properties"]
    metadata = {"kind","label","evidence","confidence","evidenceRefs","instances","sources","variants"}
    return {k:v for k,v in item.items() if k not in metadata}


def has_complete_specimen(kind: str, props: dict) -> bool:
    """Avoid replacing incomplete source evidence with a conventional control."""
    if kind in {"tab", "navigation"}:
        return all(key in props for key in ("visibleItemCount", "itemStructure", "activeIndex", "activeTreatment"))
    if kind == "button" and props.get("appearance") == "chip-group":
        return all(key in props for key in ("visibleItemCount", "itemStructure", "itemLayout", "activeIndex", "activeTreatment", "visibleLabels"))
    if kind == "sheet":
        # headerAction may be "none" or "grabber": only a recorded "close" draws a close button.
        return (
            props.get("presentation") in {"bottom-sheet", "dialog"}
            and isinstance(props.get("backdropVisible"), bool)
            and isinstance(props.get("headerAction"), str)
            and props.get("titleFontSize")
            and props.get("titleFontWeight")
            and isinstance(props.get("specimenRows"), list)
            and isinstance(props.get("primaryActionBackgroundColor"), str)
            and isinstance(props.get("primaryActionTextColor"), str)
        )
    return True


def specimen_group_item(index: int, structure: str, labels: list, active_index: int, active_treatment: str) -> str:
    parts = "<i></i>" if structure in {"icon-label", "icon-only"} else ""
    if structure in {"icon-label", "label-only"}:
        label_value = labels[index] if index < len(labels) else ordinal_label(index)
        label_markup = bilingual(label_value) if isinstance(label_value, dict) else esc(label_value)
        parts += f'<span>{label_markup}</span>'
    active = index == active_index
    treatment_attr = f' data-active-treatment="{esc(active_treatment)}"' if active else ""
    return f'<div class="specimen-item{" is-active" if active else ""}"{treatment_attr}>{parts}</div>'


def sheet_specimen_row(row: dict) -> str:
    kind = row.get("kind")
    labels = row.get("labels") if isinstance(row.get("labels"), list) else []
    active_index = row.get("activeIndex") if isinstance(row.get("activeIndex"), int) else -1
    if kind == "choice-row":
        choices = "".join(f'<div class="specimen-sheet-choice{" is-active" if index == active_index else ""}">{esc(value)}</div>' for index, value in enumerate(labels[:2]))
        return f'<div class="specimen-sheet-choice-row">{choices}</div>'
    if kind == "ratio-row":
        choices = "".join(f'<div class="specimen-sheet-ratio{" is-active" if index == active_index else ""}"><i></i><span>{esc(value)}</span></div>' for index, value in enumerate(labels[:5]))
        return f'<div class="specimen-sheet-ratio-row">{choices}</div>'
    if kind == "outline-action":
        return f'<button class="specimen-sheet-outline" type="button">{esc(row.get("label", ""))}</button>'
    if kind == "radio-list":
        return "".join(f'<div class="specimen-sheet-radio-row{" is-active" if index == active_index else ""}"><span>{esc(value)}</span><i></i></div>' for index, value in enumerate(labels[:5]))
    return ""


def component_specimen(kind: str, label: Any, props: dict) -> str:
    """Render only visible, evidence-backed component anatomy; never a generic fallback."""
    radius = safe_css(props.get("rounded", props.get("borderRadius", "18px")), "18px")
    background = safe_css(props.get("backgroundColor", "#fff"), "#fff")
    text_color = safe_css(props.get("textColor", "#fff"), "#fff")
    icon_color = safe_css(props.get("iconColor", props.get("textColor", "#222")), "#222")
    active_color = safe_css(props.get("activeColor", props.get("textColor", "#222")), "#222")
    elevation = str(props.get("elevation", "")).lower()
    shadow = "box-shadow:0 12px 24px rgba(16,24,40,.20);" if elevation and "flat" not in elevation else ""
    label_text = localized(label, "zh-CN", "")

    if kind in {"button", "icon-button"}:
        appearance = str(props.get("appearance", "label"))
        icon = str(props.get("icon", ""))
        if appearance == "chip-group":
            count = int(props["visibleItemCount"])
            labels = props.get("visibleLabels") if isinstance(props.get("visibleLabels"), list) else []
            active_index = max(0, min(count - 1, int(props["activeIndex"])))
            active_treatment = str(props["activeTreatment"])
            active_background = safe_css(props.get("activeBackgroundColor", "#fff"), "#fff")
            inactive_background = safe_css(props.get("backgroundColor", "#f4f4f4"), "#f4f4f4")
            active_border = safe_css(props.get("activeBorderColor", "#222"), "#222")
            treatment_attr = f' data-active-treatment="{esc(active_treatment)}"'
            layout = str(props.get("itemLayout", "wrap"))
            chip_padding = safe_css(props.get("paddingX", "12px"), "12px")
            chip_gap = safe_css(props.get("gap", "8px"), "8px")
            items = "".join(f'<div class="specimen-chip{" is-active" if index == active_index else ""}"{treatment_attr if index == active_index else ""}>{bilingual(labels[index]) if index < len(labels) and isinstance(labels[index], dict) else esc(labels[index]) if index < len(labels) else ordinal_label(index)}</div>' for index in range(count))
            return f'<div class="component-specimen"><div class="specimen-chip-group" data-layout="{esc(layout)}" style="--chip-padding:{esc(chip_padding)};--chip-gap:{esc(chip_gap)};--chip-radius:{esc(radius)};--chip-inactive-bg:{esc(inactive_background)};--chip-active-bg:{esc(active_background)};--chip-active-border:{esc(active_border)};--chip-active-color:{esc(active_color)};--chip-inactive-color:{esc(text_color)}">{items}</div></div>'
        if kind == "icon-button" or appearance == "icon-only":
            if icon == "menu":
                icon_markup = '<span class="specimen-icon icon-menu" aria-hidden="true"><i></i><i></i><i></i></span>'
            elif icon == "header-action":
                icon_markup = '<span class="specimen-icon icon-header-action" aria-hidden="true"></span>'
            elif icon in {"add", "plus"}:
                icon_markup = '<span class="specimen-icon icon-add" aria-hidden="true">+</span>'
            else:
                return f'<div class="component-specimen"><strong>{ui("未记录可独立重绘的图标", "No independently redrawable icon recorded")}</strong></div>'
            return f'<div class="component-specimen"><button class="specimen-button specimen-button-icon" aria-label="{esc(label_text)}" style="background:{esc(background)};color:{esc(icon_color)};border-radius:{esc(radius)}">{icon_markup}</button></div>'
        return f'<div class="component-specimen"><button class="specimen-button" style="background:{esc(background)};color:{esc(text_color)};border-radius:{esc(radius)}">{esc(label_text)}</button></div>'
    if kind in {"search", "input"}:
        # Draw only recorded anatomy: a leading search icon and a border must be observed.
        classes = "specimen-field" + ("" if props.get("leadingIcon") == "search" else " no-icon")
        border = ""
        if props.get("borderColor"):
            classes += " has-border"
            border = f'--field-border:{esc(safe_css(props["borderColor"], "#d0d4d9"))};--field-border-width:{esc(safe_css(props.get("borderWidth", "1px"), "1px"))};'
        return f'<div class="component-specimen"><div class="{classes}" style="background:{esc(background)};border-radius:{esc(radius)};{border}{shadow}"><i></i><span>{esc(label_text)}</span></div></div>'
    if kind in {"tab", "navigation"}:
        count = int(props["visibleItemCount"])
        structure = str(props["itemStructure"])
        active_index = int(props.get("activeIndex", 0))
        active_index = max(0, min(count - 1, active_index))
        visible_labels = props.get("visibleLabels") if isinstance(props.get("visibleLabels"), list) else []
        active_treatment = str(props["activeTreatment"])
        items = "".join(specimen_group_item(index, structure, visible_labels, active_index, active_treatment) for index in range(count))
        active_background = safe_css(props.get("activeBackgroundColor", "#fff"), "#fff")
        inactive_color = safe_css(props.get("inactiveColor", "#98a2b3"), "#98a2b3")
        active_border = safe_css(props.get("activeBorderColor", active_color), active_color)
        active_border_width = safe_css(props.get("activeBorderWidth", "2px"), "2px")
        active_weight = f"--specimen-active-weight:{esc(safe_css(props['activeFontWeight'], 'inherit'))};" if props.get("activeFontWeight") else ""
        return f'<div class="component-specimen"><div class="specimen-group" data-structure="{esc(structure)}" data-item-count="{count}" style="{active_weight}grid-template-columns:repeat({count},minmax(0,1fr));background:{esc(background)};--specimen-radius:{esc(radius)};--specimen-accent:{esc(active_color)};--specimen-active-bg:{esc(active_background)};--specimen-active-border:{esc(active_border)};--specimen-active-border-width:{esc(active_border_width)};--specimen-inactive:{esc(inactive_color)}">{items}</div></div>'
    if kind == "sheet":
        title = localized(props.get("title"), "zh-CN", localized(label, "zh-CN", ""))
        action = localized(props.get("primaryActionLabel"), "zh-CN", "确认")
        dialog_radius = safe_css(props.get("rounded", "28px"), "28px")
        title_size = safe_css(props.get("titleFontSize", "16px"), "16px")
        title_weight = safe_css(props.get("titleFontWeight", "600"), "600")
        action_background = safe_css(props.get("primaryActionBackgroundColor", "#000"), "#000")
        action_color = safe_css(props.get("primaryActionTextColor", "#fff"), "#fff")
        action_radius = safe_css(props.get("primaryActionRounded", "12px"), "12px")
        rows = "".join(sheet_specimen_row(row) for row in props.get("specimenRows", []) if isinstance(row, dict))
        backdrop = "rgba(24,34,48,.32)" if props.get("backdropVisible") else "transparent"
        close = f'<button class="specimen-sheet-close" type="button" aria-label="close">×</button>' if props.get("headerAction") == "close" else "<span></span>"
        grabber = '<i class="specimen-sheet-grabber"></i>' if props.get("grabberVisible") else ""
        accent = f"--radio-accent:{esc(safe_css(props['selectionColor'], '#141414'))};" if props.get("selectionColor") else ""
        return f'<div class="component-specimen"><div class="specimen-sheet-stage" style="background:{backdrop}"><div class="specimen-sheet-frame" style="{accent}border-radius:{esc(dialog_radius)} {esc(dialog_radius)} 0 0">{grabber}<div class="specimen-sheet-header"><span></span><strong class="specimen-sheet-title" style="font-size:{esc(title_size)};font-weight:{esc(title_weight)}">{esc(title)}</strong>{close}</div><div class="specimen-sheet-rows">{rows}</div><button class="specimen-sheet-action" type="button" style="background:{esc(action_background)};color:{esc(action_color)};border-radius:{esc(action_radius)}">{esc(action)}</button></div></div></div>'
    if kind == "card":
        return ""
    return ""


def isolated_shape_preview(key: str, value: str) -> str:
    lower = key.lower()
    if "circle" in lower:
        width, height = 64, 64
    elif "input" in lower:
        width, height = 240, 56
    elif "chip" in lower or "pill" in lower:
        width, height = 160, 40
    elif "button" in lower:
        width, height = 180, 48
    elif "sheet" in lower:
        width, height = 280, 120
    elif "card" in lower:
        width, height = 220, 110
    else:
        width, height = 220, 72
    display_value = rounded_dimension(value)
    radius = safe_css(display_value, "18px")
    return f'<div class="isolated-specimen"><div class="shape-surface" style="--shape-width:{width}px;--shape-height:{height}px;border-radius:{esc(radius)}"></div></div><div class="shape-key">{esc(display_value)}</div>'


def component_property_value(value: Any) -> str:
    if isinstance(value, dict) and ("zh-CN" in value or "en" in value):
        return bilingual(value)
    if isinstance(value, list):
        parts = [component_property_value(part) for part in value]
        return " / ".join(parts)
    if isinstance(value, (dict, list)):
        display_value = value
        if isinstance(value, dict):
            display_value = {key: round(number) if isinstance(number, float) else number for key, number in value.items()}
        return f'<code>{esc(json.dumps(display_value, ensure_ascii=False, sort_keys=True))}</code>'
    return f'<code>{esc(rounded_dimension(value))}</code>'


def component_property_list(props: dict) -> str:
    if not props:
        return f'<p>{ui("没有额外的可见样式属性。", "No additional visible style properties.")}</p>'
    rows = [f'<div><dt>{esc(name)}</dt><dd>{component_property_value(value)}</dd></div>' for name, value in props.items()]
    return f'<dl class="property-list">{"".join(rows)}</dl>'


def source_instance(item: dict, observations: dict[str,dict], asset_urls: dict[str,str], dimensions: dict[str, tuple[int, int]], limit: int = 6) -> str:
    records = evidence_records(item, observations)
    if not records:
        return f'<div class="source-missing">{ui("没有可用来源实例", "No source instance available")}</div>'
    figures = []
    for record in records[:limit]:
        figures.append(f'<figure class="source-instance">{evidence_image(record, asset_urls, dimensions, "source-instance-image")}</figure>')
    return f'<div class="source-instance-grid" data-instance-count="{len(figures)}">{"".join(figures)}</div>'


def component_preview_variant(key: str, variant_key: str, item: dict, data: dict, observations: dict[str,dict], asset_urls: dict[str,str], dimensions: dict[str, tuple[int, int]]) -> str:
    kind = item.get("kind"); instances = item.get("instances") if isinstance(item.get("instances"),list) else []
    props = {name:resolve_value(data,value) for name,value in component_properties(item).items()}
    label = item.get("label", variant_key.replace("-", " ").title())
    display_name = key if key == variant_key else f"{key} / {variant_key}"
    title = f'<div class="component-variant-title"><strong>{esc(display_name)}</strong>{evidence_badge(item)}</div>'
    reason = ""
    if kind in {"tab", "navigation"}:
        count = props.get("visibleItemCount"); structure = props.get("itemStructure")
        if not isinstance(count, int) or isinstance(count, bool) or count < 2 or structure not in {"icon-label", "label-only", "icon-only"} or props.get("activeTreatment") not in {"border", "fill", "underline", "tint", "none"}:
            reason = ui("缺少可见项目数量、项目结构或选中态证据，因此不生成完整分组控件。", "Visible item count, item structure, or selected-state evidence is missing; no grouped control is generated.")
    if not reason and not has_complete_specimen(kind, props):
        reason = ui("未记录足以忠实重绘的组件结构，因此仅保留页面案例证据。", "The recorded properties do not support a faithful specimen; only page-case evidence is shown.")
    if not reason and (kind not in SUPPORTED_COMPONENTS or not instances):
        reason = ui("证据不足或组件类型暂不支持，因此不生成模拟控件。", "Insufficient evidence or unsupported component kind; no simulated control is generated.")
    specimen = "" if reason else component_specimen(kind, label, props)
    if not specimen:
        empty_reason = reason or ui("截图只支持页面案例，未记录可独立重绘的组件样式。", "The screenshots support page cases only; no independently redrawable component style was recorded.")
        specimen = f'<div class="component-specimen component-specimen-empty"><strong>{empty_reason}</strong></div>'
    layout = (
        f'<div class="component-layout">'
        f'<div class="component-panel component-style-panel"><p class="component-view-label">{ui("组件样式", "Component style")}</p>{specimen}</div>'
        f'<div class="component-panel component-description-panel"><p class="component-view-label">{ui("样式说明", "Style description")}</p>{component_property_list(props)}</div>'
        f'<div class="component-panel component-cases-panel"><p class="component-view-label">{ui("页面案例", "Page cases")}</p>{source_instance(item, observations, asset_urls, dimensions)}</div>'
        f'</div>'
    )
    return f'<div class="component-variant" data-design-path="components.{esc(key)}.variants.{esc(variant_key)}">{title}{layout}</div>'


def component_preview(key: str, item: dict, data: dict, observations: dict[str,dict], asset_urls: dict[str,str], dimensions: dict[str, tuple[int, int]]) -> str:
    variants = item.get("variants") if isinstance(item.get("variants"), dict) else {}
    if variants:
        cards = []
        for variant_key, variant in variants.items():
            if not isinstance(variant, dict):
                continue
            merged = dict(item)
            merged.update(variant)
            merged["kind"] = variant.get("kind", item.get("kind"))
            cards.append(component_preview_variant(key, str(variant_key), merged, data, observations, asset_urls, dimensions))
        return f'<div class="component-variant-grid">{"".join(cards)}</div>'
    return component_preview_variant(key, key, item, data, observations, asset_urls, dimensions)


def elevation_preview(value: str, flat: bool, item: dict) -> str:
    depth = "flat" if flat else "floating"
    label = ui("无投影平面" if flat else "可见阴影", "Flat surface" if flat else "Visible shadow")
    measurement = item.get("measurement") if isinstance(item, dict) else None
    if not measurement:
        measurement = {"zh-CN":"精确 CSS 阴影值无法从静态截图可靠测得；仅记录可见效果。","en":"Exact CSS shadow metrics are not reliably measurable from static screenshots; only the visible effect is recorded."}
    return f'<div class="elevation-stage"><div class="elevation-surface" data-depth="{depth}">{label}</div></div><div class="preview-key">{esc(value)}</div><div class="elevation-measurement">{bilingual(measurement)}</div>'


def render(data: dict, asset_urls: dict[str,str] | None = None) -> str:
    asset_urls = asset_urls or {}; status=str(data.get("status","draft")); name=data.get("name","Untitled design system")
    description=data.get("description",{"zh-CN":"基于截图生成的设计规范草稿","en":"Screenshot-derived design-system draft"})
    source=data.get("source",{}) if isinstance(data.get("source"),dict) else {}; images=source.get("images",[]) if isinstance(source.get("images"),list) else []; detected=source.get("detected",{}) if isinstance(source.get("detected"),dict) else {}
    observation_items=source.get("observations",[]) if isinstance(source.get("observations"),list) else []; observations={str(i.get("id")):i for i in observation_items if isinstance(i,dict) and i.get("id")}; dimensions=image_dimensions(data)

    source_figures=[]
    for item in images:
        filename=str(item.get("file","unknown")) if isinstance(item,dict) else str(item); url=asset_urls.get(filename)
        media=f'<img src="{esc(url)}" alt="{esc(filename)}">' if url else f'<div class="source-missing">{esc(filename)}</div>'
        duplicate=f'<span class="source-duplicate-badge">{ui("重复", "Duplicate")}</span>' if isinstance(item,dict) and item.get("duplicateOf") else ""
        source_figures.append(f'<figure class="source-figure">{media}{duplicate}</figure>')
    if not source_figures: source_figures.append(f'<div class="source-missing">{ui("未记录来源图片", "No source images recorded")}</div>')
    meta_cards=[]
    for key,item in detected.items():
        if not isinstance(item,dict): continue
        label=META_LABELS.get(key,{"zh-CN":key,"en":key})
        meta_cards.append(f'<div class="meta-item"><strong>{bilingual(label)}</strong><span>{esc(item.get("value","unknown"))}</span> {evidence_badge(item)}<div class="value">{ui("置信度","Confidence")}: {esc(item.get("confidence",0))}</div></div>')
    if not meta_cards: meta_cards.append(f'<div class="meta-item"><strong>{ui("自动识别","Auto detection")}</strong><span>{ui("旧版数据未记录","Not recorded in legacy data")}</span></div>')

    color_cards=[]
    for key,item in token_items(data.get("colors")):
        value=item.get("value","transparent")
        color_cards.append(f'<article class="card" data-design-path="colors.{esc(key)}"><div class="swatch" style="background:{esc(safe_css(value,"transparent"))}"></div><div class="token"><strong>{esc(key)}</strong>{evidence_badge(item)}</div><div class="value">{esc(value)}</div><p>{bilingual(item.get("role",""))}</p>{evidence_sources(item,observations,asset_urls,"color-"+key,dimensions)}</article>')
    if not color_cards: color_cards.append(f'<article class="card"><p>{ui("未记录有证据的颜色 token。","No evidence-backed color tokens recorded.")}</p></article>')

    type_rows=[]
    for key,item in token_items(data.get("typography")):
        styles=";".join(f"{css}:{safe_css(item[prop])}" for prop,css in TYPE_STYLE_MAP.items() if prop in item and str(item[prop]).lower() != "unknown")
        font_size=item.get("fontSize","unknown")
        if str(font_size).lower()=="unknown" and item.get("fontSizeRange"): font_size=f'unknown · {item["fontSizeRange"]}'
        family=item.get("fontFamily","unknown")
        family_value = ui("未确认","Unconfirmed") if str(family).lower() == "unknown" else f'<code>{esc(family)}</code>'
        type_rows.append(f'<tr data-design-path="typography.{esc(key)}"><td><strong>{esc(key)}</strong><br>{evidence_badge(item)}</td><td><div class="type-sample" style="{esc(styles)}">{ui("设计规范示例文字","Design system sample text")}</div></td><td>{family_value}</td><td><code>{esc(font_size)}</code>{type_details(item)}</td><td>{evidence_sources(item,observations,asset_urls,"type-"+key,dimensions)}</td></tr>')
    if not type_rows: type_rows.append(f'<tr><td colspan="5">{ui("未记录有证据的字体 token。","No evidence-backed typography tokens recorded.")}</td></tr>')

    spacing_rows=[]
    for key,item in token_items(data.get("spacing")):
        value=item.get("value","0px"); display_value=rounded_dimension(value); match=re.fullmatch(r"([0-9.]+)px",str(display_value).strip()); width=min(160,float(match.group(1))) if match else 2
        spacing_rows.append(f'<div class="spacing-row" data-design-path="spacing.{esc(key)}"><strong>{esc(key)}{measurement_summary(item)}</strong><span class="value">{esc(display_value)}</span><div class="spacing-track"><div class="bar" style="width:{width}px"></div></div>{evidence_sources(item,observations,asset_urls,"spacing-"+key,dimensions)}</div>')
    if spacing_rows:
        spacing_table = f'<div class="spacing-table"><div class="spacing-header"><span>Token</span><span>{ui("数值","Value")}</span><span>{ui("比例","Scale")}</span><span>{ui("来源","Sources")}</span></div>{"".join(spacing_rows)}</div>'
    else:
        spacing_table = f'<p>{ui("未记录有证据的间距 token。","No evidence-backed spacing tokens recorded.")}</p>'

    shape_cards=[]
    for key,item in token_items(data.get("rounded")):
        value=str(item.get("value","0px"))
        shape_cards.append(f'<article class="card" data-design-path="rounded.{esc(key)}"><div class="token"><strong>{esc(key)}</strong>{evidence_badge(item)}</div>{measurement_summary(item)}{isolated_shape_preview(key,value)}{evidence_sources(item,observations,asset_urls,"shape-"+key,dimensions)}</article>')
    if not shape_cards: shape_cards.append(f'<article class="card"><p>{ui("未记录有证据的圆角 token。","No evidence-backed radius tokens recorded.")}</p></article>')

    elevation_cards=[]
    for key,item in token_items(data.get("elevation")):
        value=str(item.get("value","unknown")); flat="flat" in value.lower() or "flat" in key.lower()
        elevation_cards.append(f'<article class="card card-flat" data-design-path="elevation.{esc(key)}"><div class="token"><strong>{esc(key)}</strong>{evidence_badge(item)}</div>{elevation_preview(value,flat,item)}{evidence_sources(item,observations,asset_urls,"elevation-"+key,dimensions)}</article>')
    if not elevation_cards: elevation_cards.append(f'<article class="card"><p>{ui("未记录有证据的层级 token。","No evidence-backed elevation tokens recorded.")}</p></article>')

    component_cards=[]
    for key,item in token_items(data.get("components")):
        component_cards.append(f'<article class="card" data-design-path="components.{esc(key)}">{component_preview(key,item,data,observations,asset_urls,dimensions)}</article>')
    if not component_cards: component_cards.append(f'<article class="card"><p>{ui("截图中没有记录到可验证的组件。","No verifiable components were recorded from the screenshots.")}</p></article>')

    issues=[]
    for item in data.get("conflicts",[]) if isinstance(data.get("conflicts"),list) else []:
        if isinstance(item,dict):
            candidates=", ".join(str(c.get("value")) for c in item.get("candidates",[]) if isinstance(c,dict)); issues.append(f'<li><strong>{esc(item.get("path",item.get("id","conflict")))}</strong>: {bilingual(item.get("reason",""))}<div class="value">{esc(candidates)}</div></li>')
        else: issues.append(f'<li>{esc(item)}</li>')
    for item in data.get("unknowns",[]) if isinstance(data.get("unknowns"),list) else []: issues.append(f'<li>{bilingual(item.get("reason",item.get("path","unknown"))) if isinstance(item,dict) else esc(item)}</li>')
    if not issues: issues.append(f'<li>{ui("没有未解决的冲突或未知项。","No unresolved conflicts or unknowns.")}</li>')

    documentation=data.get("documentation",{}) if isinstance(data.get("documentation"),dict) else {}
    principle_cards=[]
    for item in documentation.get("principles",[]) if isinstance(documentation.get("principles"),list) else []:
        if not isinstance(item,dict): continue
        principle_cards.append(documentation_card(principle_title(item),{"status":item.get("evidence", item.get("status", "unknown")),"summary":principle_summary(item),"evidenceRefs":item.get("evidenceRefs",[])},f"principles.{item.get('id', item.get('title', 'unknown'))}",observations,asset_urls,dimensions))
    if not principle_cards: principle_cards.append(documentation_card({"zh-CN":"设计原则","en":"Design principles"},None,"principles",observations,asset_urls,dimensions))
    doc_specs=[
        ("iconographyAndImagery",{"zh-CN":"图标与图像","en":"Iconography & imagery"}),
        ("motion",{"zh-CN":"动效","en":"Motion"}),
        ("patternsAndTemplates",{"zh-CN":"模式与模板","en":"Patterns & templates"}),
        ("accessibility",{"zh-CN":"无障碍","en":"Accessibility"}),
        ("localization",{"zh-CN":"本地化","en":"Localization"}),
        ("themesAndPlatforms",{"zh-CN":"主题与平台变体","en":"Themes & platform variants"}),
    ]
    doc_cards=[documentation_card(title,documentation.get(key),f"documentation.{key}",observations,asset_urls,dimensions) for key,title in doc_specs]
    variant_cards=[]
    for key,item in data.get("variants",{}).items() if isinstance(data.get("variants"),dict) else []:
        variant_cards.append(f'<article class="card prose-card" data-design-path="variants.{esc(key)}"><h3>{esc(key)}</h3><p class="value">{esc(json.dumps(item,ensure_ascii=False,sort_keys=True))}</p></article>')
    if not variant_cards: variant_cards.append(documentation_card({"zh-CN":"变体","en":"Variants"},None,"variants",observations,asset_urls,dimensions))
    dos=documentation.get("dos",[]) if isinstance(documentation.get("dos"),list) else []
    donts=documentation.get("donts",[]) if isinstance(documentation.get("donts"),list) else []
    guidance=[f'<li>{ui("应","Do")}: {bilingual(item)}</li>' for item in dos]+[f'<li>{ui("不应","Don’t")}: {bilingual(item)}</li>' for item in donts]
    if not guidance: guidance=[f'<li>{ui("没有记录额外规则。","No additional guidance recorded.")}</li>']

    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(name)} · Design Preview</title><style>{preview_styles()}</style></head><body><main>
<header><div><p class="eyebrow">{ui("截图设计规范","Screenshot-derived design system")}</p><h1>{esc(name)}</h1><p>{bilingual(description)}</p></div><div class="header-actions"><span class="status" data-status="{esc(status)}">{ui("草稿" if status=="draft" else "已确认",status)}</span><div class="locale-toggle" aria-label="Language"><button type="button" data-set-locale="zh-CN" aria-pressed="true">中文</button><button type="button" data-set-locale="en" aria-pressed="false">EN</button></div></div></header>
<section><h2>{ui("原图信息","Source information")}</h2><div class="section-panel"><div class="source-strip" aria-label="Source screenshots">{"".join(source_figures)}</div><div class="meta-grid">{"".join(meta_cards)}</div></div></section>
<section><h2>{ui("设计原则","Design principles")}</h2><div class="section-panel"><div class="prose-grid">{"".join(principle_cards)}</div></div></section>
<section><h2>{ui("颜色","Colors")}</h2><div class="section-panel"><div class="grid token-grid">{"".join(color_cards)}</div></div></section>
<section><h2>{ui("字体","Typography")}</h2><div class="section-panel table-wrap"><table class="token-table"><thead><tr><th>Token</th><th>{ui("示例","Sample")}</th><th>{ui("字体族","Family")}</th><th>{ui("字号","Size")}</th><th>{ui("来源","Sources")}</th></tr></thead><tbody>{"".join(type_rows)}</tbody></table></div></section>
<section><h2>{ui("间距","Spacing")}</h2><div class="section-panel">{spacing_table}</div></section>
<section><h2>{ui("形状与层级","Shapes & elevation")}</h2><div class="section-panel"><div class="visual-stack"><div class="visual-group"><h3 class="section-subhead">{ui("形状","Shapes")}</h3><div class="shape-grid token-grid">{"".join(shape_cards)}</div></div><div class="visual-group"><h3 class="section-subhead">{ui("层级与阴影","Elevation & depth")}</h3><div class="elevation-grid token-grid">{"".join(elevation_cards)}</div></div></div></div></section>
<section><h2>{ui("组件","Components")}</h2><div class="section-panel"><div class="component-grid">{"".join(component_cards)}</div></div></section>
<section><h2>{ui("更多规范","More guidance")}</h2><div class="section-panel"><div class="prose-grid">{"".join(doc_cards)}</div></div></section>
<section><h2>{ui("冲突与未知项","Conflicts and unknowns")}</h2><div class="section-panel"><ul class="issue-list">{"".join(issues)}</ul></div></section>
</main>{SCRIPT}</body></html>'''


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("tokens",type=Path); parser.add_argument("--output",type=Path,required=True); parser.add_argument("--source-dir",type=Path)
    args=parser.parse_args(); data=json.loads(args.tokens.read_text(encoding="utf-8")); args.output.parent.mkdir(parents=True,exist_ok=True)
    assets=prepare_source_assets(data,args.source_dir,args.output); args.output.write_text(render(data,assets),encoding="utf-8")
    print(f"Wrote preview to {args.output} ({len(assets)} source images copied)"); return 0


if __name__ == "__main__": raise SystemExit(main())
