// Lazy-loaded Migration & Rollback Assistant ("切换助理") view.

const SOURCES = [
  "xiaomi_home",
  "xiaomi_miot",
  "xiaomi_miio",
  "xiaomi_ble",
  "aqara_gateway",
  "xiaomi_gateway3",
];

const L = {
  zh: {
    title: "切换助理 · 无感迁移与回滚",
    hint: "自动扫描 xiaomi_home / xiaomi_miot / xiaomi_miio / xiaomi_ble / aqara_gateway / xiaomi_gateway3，在保留 entity_id、区域、标签、别名与自动化引用的前提下安全移交至 UniHome，并支持 SHA-256 校验的一键无损回滚。",
    scan: "一键扫描",
    dry_run: "预演 (Dry-Run)",
    apply: "执行迁移",
    backup_now: "仅创建备份",
    sources_title: "来源集成分布",
    all_sources: "全部来源",
    devices: "匹配设备",
    exact: "同域精确移交",
    cross: "跨域变更提示",
    unmatched: "未匹配实体",
    refs: "自动化/脚本/看板引用",
    refs_ok: "entity_id 保留无需修改",
    refs_warn: "需手动检查",
    opts_title: "迁移选项",
    opt_backup: "迁移前自动创建 SHA-256 校验备份",
    opt_rename: "原样保留 source entity_id（推荐）",
    opt_meta: "复制自定义名称、图标、区域、别名、标签与选项",
    opt_disable_ent: "停用已移交的原集成实体",
    opt_disable_entry: "完全切换：停用原集成配置条目",
    tag: "备份备注标签（可选）",
    tag_ph: "例如：切换前快照",
    preview_title: "预演与冲突预览",
    preview_empty: "点击「一键扫描」或「预演 (Dry-Run)」查看将移交的实体、跨域冲突及自动化影响。",
    handovers: "将移交的实体",
    cross_list: "跨域匹配（不自动改域，需手动核对）",
    ref_list: "自动化 / 脚本 / 场景 / 看板引用影响",
    backups_title: "备份与一键回滚 (SHA-256)",
    no_backups: "暂无迁移备份。执行迁移前会自动生成可校验的一键回滚快照。",
    restore: "一键回滚",
    export_btn: "导出",
    delete_btn: "删除",
    import_title: "导入备份 JSON",
    import_ph: "粘贴导出的备份 JSON 内容（恢复前自动校验 SHA-256）…",
    import_btn: "校验并导入",
    valid: "校验通过",
    invalid: "校验失败",
    preserved: "已保留",
    warning: "需核对",
    no_scan: "尚未扫描，点击右上角「一键扫描」开始分析。",
  },
  en: {
    title: "Migration & Rollback Assistant",
    hint: "Scan xiaomi_home, xiaomi_miot, xiaomi_miio, xiaomi_ble, aqara_gateway, and xiaomi_gateway3 to seamlessly hand over entity IDs, areas, labels, aliases, and options to UniHome with SHA-256 verified one-click rollback.",
    scan: "Scan now",
    dry_run: "Dry-Run",
    apply: "Apply Migration",
    backup_now: "Create Backup",
    sources_title: "Source Integration Breakdown",
    all_sources: "All sources",
    devices: "Matched devices",
    exact: "Exact handovers",
    cross: "Cross-domain",
    unmatched: "Unmatched",
    refs: "Automation / Dashboard refs",
    refs_ok: "preserved cleanly",
    refs_warn: "needs review",
    opts_title: "Migration Options",
    opt_backup: "Create SHA-256 verified backup first",
    opt_rename: "Preserve original entity_ids (recommended)",
    opt_meta: "Copy custom names, icons, areas, aliases, labels & options",
    opt_disable_ent: "Disable migrated source entities",
    opt_disable_entry: "Full cutover: disable source config entries",
    tag: "Backup tag (optional)",
    tag_ph: "e.g. pre-cutover snapshot",
    preview_title: "Impact, Conflicts & Dry-Run Preview",
    preview_empty: "Click Scan now or Dry-Run to inspect entity handovers, cross-domain notices, and automation references.",
    handovers: "Planned entity handovers",
    cross_list: "Cross-domain matches (manual handling required)",
    ref_list: "Automation / Script / Scene / Dashboard references",
    backups_title: "Backups & One-Click Rollback (SHA-256)",
    no_backups: "No migration backups yet. Applying migration automatically creates a verified rollback snapshot.",
    restore: "Rollback",
    export_btn: "Export",
    delete_btn: "Delete",
    import_title: "Import Backup JSON",
    import_ph: "Paste exported backup JSON (SHA-256 is verified before storing)…",
    import_btn: "Verify & Import",
    valid: "SHA-256 OK",
    invalid: "Checksum invalid",
    preserved: "Preserved",
    warning: "Review",
    no_scan: "Not scanned yet. Click Scan now to inspect source integrations.",
  },
};

function loc(lang) {
  return lang && lang.startsWith("zh") ? L.zh : L.en;
}

function escHtml(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function boolOpt(draft, key, fallback) {
  return draft && draft[key] !== undefined ? !!draft[key] : fallback;
}

function renderKpi(icon, cls, num, label, esc) {
  return `<div class="card tile">
    <div class="ic ${cls}">${icon}</div>
    <div><div class="n num">${esc(num)}</div><div class="l">${esc(label)}</div></div>
  </div>`;
}

function renderSources(plan, d, s, esc) {
  const bySrc = (plan && plan.by_source) || {};
  const selected = Array.isArray(d.sources) ? new Set(d.sources) : null;
  return `<article class="card" style="margin-bottom:16px">
    <h2><span>${esc(s.sources_title)}</span><span class="sp"></span>
      <button type="button" class="btn sm${!selected ? " pri" : ""}" data-a="lazy" data-mod="migration" data-fn="src_all">${esc(s.all_sources)}</button>
    </h2>
    <div class="grid gd">${SOURCES.map((src) => {
      const st = bySrc[src] || { devices: 0, matched_devices: 0, entities: 0, exact_matches: 0, cross_domain: 0, unmatched: 0 };
      const on = !selected || selected.has(src);
      const hasAny = (st.devices || 0) > 0 || (st.entities || 0) > 0;
      return `<div class="card" style="padding:14px;cursor:pointer;${on ? "border-color:color-mix(in oklab,var(--uh-pri) 45%,var(--uh-div))" : "opacity:.65"}" data-a="lazy" data-mod="migration" data-fn="src_toggle" data-src="${esc(src)}">
        <div class="acts" style="margin-bottom:8px">
          <b style="font-size:13.5px"><code>${esc(src)}</code></b>
          <span class="sp"></span>
          <span class="pill num ${hasAny ? "pri" : ""}">${esc(st.matched_devices ?? 0)}/${esc(st.devices ?? 0)}</span>
        </div>
        <div class="kv-rows">
          <div class="kv"><span>${esc(s.exact)}</span><span class="num ok">${esc(st.exact_matches ?? 0)}</span></div>
          <div class="kv"><span>${esc(s.cross)}</span><span class="num warn">${esc(st.cross_domain ?? 0)}</span></div>
          <div class="kv"><span>${esc(s.unmatched)}</span><span class="num">${esc(st.unmatched ?? 0)}</span></div>
        </div>
      </div>`;
    }).join("")}</div>
  </article>`;
}

function renderPreview(plan, dryRun, s, icon, esc) {
  const matches = (plan && plan.matches) || [];
  const cross = (plan && plan.cross_domain) || [];
  const refs = (plan && plan.references) || [];
  const handovers = (dryRun && dryRun.entity_handovers) || [];
  const hasContent = matches.length || cross.length || refs.length || handovers.length;

  return `<article class="card" style="margin-bottom:16px">
    <h2>${icon("text-box-outline", 20)}<span>${esc(s.preview_title)}</span><span class="sp"></span>
      ${dryRun ? `<span class="pill pri">DRY-RUN</span>` : ""}
    </h2>
    ${!hasContent ? `<div class="empty" style="padding:24px 16px"><p>${esc(plan ? s.preview_empty : s.no_scan)}</p></div>` : `
      ${cross.length ? `<div class="banner warn" style="margin-bottom:12px">${icon("alert-outline", 18)}<div><b>${esc(s.cross_list)} (${cross.length})</b><div style="margin-top:6px;display:grid;gap:4px">${cross.slice(0, 20).map((c) => `<div><code>${esc(c.source_entity_id)}</code> → <code>${esc(c.target_entity_id)}</code> <span class="muted">(${esc(c.source_domain)} → ${esc(c.target_domain)})</span></div>`).join("")}</div></div></div>` : ""}
      ${refs.length ? `<details class="sub-card" open><summary><span>${esc(s.ref_list)} (${refs.length})</span><span class="sp"></span>${icon("chevron-down", 16, "chev")}</summary><div class="sub-card-body">${refs.slice(0, 30).map((r) => `<div class="row">
        <div class="name"><b><code>${esc(r.entity_id)}</code></b><small>${(r.locations || []).map((l) => `${esc(l.file)} ×${esc(l.count)}`).join(" · ")}</small></div>
        <span class="pill ${r.status === "preserved" ? "ok" : "warn"}">${esc(r.status === "preserved" ? s.preserved : s.warning)}</span>
      </div>`).join("")}</div></details>` : ""}
      ${matches.length ? `<details class="sub-card" ${matches.length <= 12 ? "open" : ""}><summary><span>${esc(s.handovers)} (${matches.length})</span><span class="sp"></span>${icon("chevron-down", 16, "chev")}</summary><div class="sub-card-body">${matches.slice(0, 40).map((m) => `<div class="row">
        <div class="name"><b><code>${esc(m.source_entity_id)}</code></b><small>← <code>${esc(m.target_entity_id)}</code> · <span class="cat-tag">${esc(m.match_reason)}</span></small></div>
        <span class="pill ok">${esc(m.source_platform)}</span>
      </div>`).join("")}</div></details>` : ""}
    `}
  </article>`;
}

function renderBackups(backups, d, busy, s, icon, esc) {
  const isImp = busy && busy.has("migration_import");
  return `<article class="card">
    <h2>${icon("shield-key-outline", 20)}<span>${esc(s.backups_title)}</span><span class="sp"></span>
      <span class="pill num">${backups.length}</span>
    </h2>
    ${backups.length ? backups.map((b) => `<div class="row">
      <div class="name">
        <b><code>${esc(b.backup_id)}</code>${b.tag ? ` <span class="cat-tag">${esc(b.tag)}</span>` : ""}</b>
        <small>${esc(b.created_at || "–")} · <span class="num">${esc(b.entity_count ?? 0)}</span> entities · <code>${esc(String(b.sha256 || "").slice(0, 12))}</code></small>
      </div>
      <div class="acts">
        <span class="pill ${b.valid !== false ? "ok" : "err"}">${esc(b.valid !== false ? s.valid : s.invalid)}</span>
        <button type="button" class="btn sm" data-a="lazy" data-mod="migration" data-fn="export" data-id="${esc(b.backup_id)}">${icon("arrow-down", 14)}${esc(s.export_btn)}</button>
        <button type="button" class="btn sm pri" data-a="lazy" data-mod="migration" data-fn="restore" data-id="${esc(b.backup_id)}" ${b.valid === false ? "disabled" : ""}>${icon("refresh", 14)}${esc(s.restore)}</button>
        <button type="button" class="btn sm danger-ghost" data-a="lazy" data-mod="migration" data-fn="delete" data-id="${esc(b.backup_id)}">${icon("close", 14)}${esc(s.delete_btn)}</button>
      </div>
    </div>`).join("") : `<div class="empty" style="padding:20px 16px"><p>${esc(s.no_backups)}</p></div>`}
    <div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--uh-div)">
      <div class="field"><span>${esc(s.import_title)}</span>
        <textarea rows="3" data-bind="lazy.migration.import_json" placeholder="${esc(s.import_ph)}" spellcheck="false">${esc(d.import_json || "")}</textarea>
      </div>
      <div class="acts" style="margin-top:8px">
        <button type="button" class="btn sm" data-a="lazy" data-mod="migration" data-fn="import" ${isImp || !(d.import_json || "").trim() ? "disabled" : ""}>${icon("arrow-up", 14)}${esc(s.import_btn)}</button>
      </div>
    </div>
  </article>`;
}

export function render({ data, busy, esc = escHtml, icon, lang, draft }) {
  const s = loc(lang);
  const st = data || {};
  const d = draft || {};
  const plan = st.plan || null;
  const counts = (plan && plan.counts) || {};
  const backups = Array.isArray(st.backups) ? st.backups : [];
  const isBusy = busy && (busy.has("migration_scan") || busy.has("migration_apply") || busy.has("migration_restore"));

  const optBackup = boolOpt(d, "backup", true);
  const optRename = boolOpt(d, "rename_entity_ids", true);
  const optMeta = boolOpt(d, "copy_metadata", true);
  const optDisEnt = boolOpt(d, "disable_source_entities", true);
  const optDisEntry = boolOpt(d, "disable_source_entries", false);

  return `
<article class="card" style="margin-bottom:16px">
  <h2>${icon("swap-horizontal", 20)}<span>${esc(s.title)}</span><span class="sp"></span>
    <span class="acts">
      <button type="button" class="btn sm pri" data-a="lazy" data-mod="migration" data-fn="scan" ${isBusy ? "disabled" : ""}>${icon("refresh", 14, busy && busy.has("migration_scan") ? "spin" : "")}${esc(s.scan)}</button>
      <button type="button" class="btn sm" data-a="lazy" data-mod="migration" data-fn="backup" ${isBusy || !plan ? "disabled" : ""}>${icon("shield-key-outline", 14)}${esc(s.backup_now)}</button>
    </span>
  </h2>
  <p class="muted" style="margin:0 0 14px;font-size:13px">${esc(s.hint)}</p>
  <div class="grid g4" style="margin-bottom:14px">
    ${renderKpi(icon("devices", 22), "", `${counts.matched_devices ?? 0}/${counts.source_devices ?? 0}`, s.devices, esc)}
    ${renderKpi(icon("check", 22), "ok", counts.matched_entities ?? 0, s.exact, esc)}
    ${renderKpi(icon("alert-outline", 22), counts.cross_domain ? "warn" : "", counts.cross_domain ?? 0, s.cross, esc)}
    ${renderKpi(icon("information-outline", 22), counts.references_warn ? "warn" : "ok", `${counts.references_preserved ?? 0}/${counts.references_total ?? 0}`, s.refs, esc)}
  </div>
  <div style="display:grid;gap:6px;margin-bottom:12px">
    <label class="tog-row"><input type="checkbox" class="sw" data-bind="lazy.migration.backup" ${optBackup ? "checked" : ""}><span>${esc(s.opt_backup)}</span></label>
    <label class="tog-row"><input type="checkbox" class="sw" data-bind="lazy.migration.rename_entity_ids" ${optRename ? "checked" : ""}><span>${esc(s.opt_rename)}</span></label>
    <label class="tog-row"><input type="checkbox" class="sw" data-bind="lazy.migration.copy_metadata" ${optMeta ? "checked" : ""}><span>${esc(s.opt_meta)}</span></label>
    <label class="tog-row"><input type="checkbox" class="sw" data-bind="lazy.migration.disable_source_entities" ${optDisEnt ? "checked" : ""}><span>${esc(s.opt_disable_ent)}</span></label>
    <label class="tog-row"><input type="checkbox" class="sw" data-bind="lazy.migration.disable_source_entries" ${optDisEntry ? "checked" : ""}><span>${esc(s.opt_disable_entry)}</span></label>
  </div>
  <div class="form-grid" style="margin-bottom:12px">
    <label class="field span2"><span>${esc(s.tag)}</span><input data-bind="lazy.migration.tag" value="${esc(d.tag || "")}" placeholder="${esc(s.tag_ph)}"></label>
  </div>
  <div class="card-foot">
    <button type="button" class="btn sm" data-a="lazy" data-mod="migration" data-fn="dry_run" ${isBusy || !plan ? "disabled" : ""}>${esc(s.dry_run)}</button>
    <button type="button" class="btn sm pri" data-a="lazy" data-mod="migration" data-fn="apply" ${isBusy || !plan ? "disabled" : ""}>${icon("home-import-outline", 15)}${esc(s.apply)}</button>
  </div>
</article>
${renderSources(plan, d, s, esc)}
${renderPreview(plan, st.dry_run, s, icon, esc)}
${renderBackups(backups, d, busy, s, icon, esc)}`;
}

function wsCmd(WS, key, fallback) {
  return (WS && WS[key]) || fallback;
}

function downloadJson(filename, obj) {
  if (typeof document === "undefined" || typeof Blob === "undefined") return;
  const blob = new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function handleAction({ fn, ds, panel, WS }) {
  const s = panel._s;
  const d = ((s.lazyDraft = s.lazyDraft || {}).migration = s.lazyDraft.migration || {});
  const cur = (s.migration = s.migration || {});
  const sources = Array.isArray(d.sources) && d.sources.length ? d.sources : null;

  if (fn === "src_all") {
    delete d.sources;
    return panel._render();
  }
  if (fn === "src_toggle") {
    const src = ds.src;
    if (!src) return;
    const set = new Set(Array.isArray(d.sources) ? d.sources : SOURCES);
    if (set.has(src)) set.delete(src);
    else set.add(src);
    d.sources = [...set];
    return panel._render();
  }

  const optionsPayload = {
    backup: boolOpt(d, "backup", true),
    rename_entity_ids: boolOpt(d, "rename_entity_ids", true),
    copy_metadata: boolOpt(d, "copy_metadata", true),
    disable_source_entities: boolOpt(d, "disable_source_entities", true),
    disable_source_entries: boolOpt(d, "disable_source_entries", false),
    tag: (d.tag || "").trim() || null,
    sources,
  };

  if (fn === "scan") {
    panel._busy.add("migration_scan");
    panel._render();
    try {
      cur.plan = await panel._ws(wsCmd(WS, "MIGRATION_SCAN", "unihome/migration_scan"), { sources });
      cur.backups = await panel._ws(wsCmd(WS, "MIGRATION_BACKUPS", "unihome/migration_backups"), {});
      cur.dry_run = null;
    } finally {
      panel._busy.delete("migration_scan");
    }
    return panel._render();
  }

  if (fn === "backup") {
    panel._busy.add("migration_apply");
    panel._render();
    try {
      await panel._ws(wsCmd(WS, "MIGRATION_BACKUP", "unihome/migration_backup"), {
        plan: cur.plan,
        tag: optionsPayload.tag,
      });
      cur.backups = await panel._ws(wsCmd(WS, "MIGRATION_BACKUPS", "unihome/migration_backups"), {});
      panel._toast(panel.t ? panel.t.saved : "Saved");
    } finally {
      panel._busy.delete("migration_apply");
    }
    return panel._render();
  }

  if (fn === "dry_run" || fn === "apply") {
    panel._busy.add("migration_apply");
    panel._render();
    try {
      const res = await panel._ws(wsCmd(WS, "MIGRATION_APPLY", "unihome/migration_apply"), {
        ...optionsPayload,
        plan: cur.plan,
        dry_run: fn === "dry_run",
      });
      if (fn === "dry_run") {
        cur.dry_run = res;
      } else {
        cur.last_apply = res;
        cur.dry_run = null;
        cur.backups = await panel._ws(wsCmd(WS, "MIGRATION_BACKUPS", "unihome/migration_backups"), {});
        panel._toast(panel.t ? panel.t.saved : "Applied");
      }
    } finally {
      panel._busy.delete("migration_apply");
    }
    return panel._render();
  }

  if (fn === "restore") {
    const id = ds.id;
    if (!id) return;
    panel._busy.add("migration_restore");
    panel._render();
    try {
      cur.last_restore = await panel._ws(wsCmd(WS, "MIGRATION_RESTORE", "unihome/migration_restore"), { backup_id: id });
      panel._toast(panel.t ? panel.t.saved : "Restored");
    } finally {
      panel._busy.delete("migration_restore");
    }
    return panel._render();
  }

  if (fn === "export") {
    const id = ds.id;
    if (!id) return;
    const payload = await panel._ws(wsCmd(WS, "MIGRATION_EXPORT", "unihome/migration_export"), { backup_id: id });
    if (payload) downloadJson(`${id}.json`, payload);
    return;
  }

  if (fn === "delete") {
    const id = ds.id;
    if (!id) return;
    await panel._ws(wsCmd(WS, "MIGRATION_DELETE", "unihome/migration_delete"), { backup_id: id });
    cur.backups = await panel._ws(wsCmd(WS, "MIGRATION_BACKUPS", "unihome/migration_backups"), {});
    return panel._render();
  }

  if (fn === "import") {
    const raw = (d.import_json || "").trim();
    if (!raw) return;
    panel._busy.add("migration_import");
    panel._render();
    try {
      await panel._ws(wsCmd(WS, "MIGRATION_IMPORT", "unihome/migration_import"), { data: raw });
      delete d.import_json;
      cur.backups = await panel._ws(wsCmd(WS, "MIGRATION_BACKUPS", "unihome/migration_backups"), {});
      panel._toast(panel.t ? panel.t.saved : "Imported");
    } finally {
      panel._busy.delete("migration_import");
    }
    return panel._render();
  }
}
