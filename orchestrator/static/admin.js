(() => {
  let selectedPattern = "auto";
  let selectedRequestId = null;
  let mediaRecorder = null;
  let audioChunks = [];
  const adminSessionId = "admin-diag-" + Math.random().toString(16).slice(2, 8);

  const $ = (id) => document.getElementById(id);
  $("adminSessionId").textContent = adminSessionId;

  function escapeHtml(str) {
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  async function refreshHealth() {
    try {
      const resp = await fetch("/v1/services/health");
      const data = await resp.json();
      const grid = $("healthGrid");
      grid.innerHTML = "";

      const entries = [
        ["orchestrator", { ...(data.orchestrator || {}), url: window.location.origin }],
        ["stt (TerminalSTT)", data.services?.stt || {}],
        ["llm (TerminalLLM)", data.services?.llm || {}],
        ["tts (TerminalTTS)", data.services?.tts || {}],
      ];
      if (data.services?.tts_fallback) {
        entries.push(["tts_fallback", data.services.tts_fallback]);
      }

      entries.forEach(([title, info]) => {
        const ok = info.status === "ready";
        const model = info.model_info?.model || info.model || "-";
        const device = info.model_info?.device || info.device || "-";
        const rss = info.system?.process_rss_mb != null ? `${info.system.process_rss_mb} MB` : "-";
        const cpu = info.system?.cpu_percent != null ? `${info.system.cpu_percent}%` : "-";
        const card = document.createElement("div");
        card.className = `health-card ${ok ? "ok" : "bad"}`;
        card.innerHTML = `
          <div class="health-card-title">
            <span>${escapeHtml(title)}</span>
            <span class="badge ${ok ? "ok" : "error"}">${escapeHtml(info.status || "unknown")}</span>
          </div>
          <div class="health-card-meta">
            url: ${escapeHtml(info.url || "-")}<br/>
            model: ${escapeHtml(model)} (${escapeHtml(device)})<br/>
            rss: ${escapeHtml(rss)} | cpu: ${escapeHtml(cpu)}
          </div>
        `;
        grid.appendChild(card);
      });
      $("healthUpdatedAt").textContent = "آخرین بررسی: " + new Date().toLocaleTimeString("fa-IR");
    } catch (_) {}
  }

  async function refreshTraces() {
    try {
      const resp = await fetch("/v1/admin/traces?limit=20");
      const data = await resp.json();
      const traces = data.traces || [];
      $("traceCount").textContent = `${traces.length} مورد`;

      const list = $("traceList");
      list.innerHTML = "";
      if (!traces.length) {
        list.innerHTML = `<div class="muted">هنوز درخواستی ثبت نشده است. از چت (/) یا ابزار تست بالا یک درخواست بفرستید.</div>`;
        return;
      }

      if (!selectedRequestId || !traces.some((t) => t.request_id === selectedRequestId)) {
        selectedRequestId = traces[0].request_id;
      }

      traces.forEach((tr) => {
        const row = document.createElement("div");
        row.className = "trace-row" + (tr.request_id === selectedRequestId ? " active" : "");
        const pat = tr.llm?.pattern || tr.planner?.selected_pattern || "-";
        const e2e = tr.timing_ms?.end_to_end != null ? `${tr.timing_ms.end_to_end} ms` : "-";
        const preview = tr.planner?.fixed_text || tr.stt?.text || tr.error_code || "-";
        row.innerHTML = `
          <div>
            <span class="badge ${escapeHtml(tr.status || "error")}">${escapeHtml(tr.status || "error")}</span>
            <strong>${escapeHtml(pat)}</strong>
            <span class="muted">(${escapeHtml(tr.session_id || "-")})</span>
            — ${escapeHtml(preview.slice(0, 60))}
          </div>
          <div class="muted">${escapeHtml(e2e)}</div>
        `;
        row.addEventListener("click", () => {
          selectedRequestId = tr.request_id;
          renderTraceDetail(tr);
          refreshTraces();
        });
        list.appendChild(row);
      });

      const current = traces.find((t) => t.request_id === selectedRequestId) || traces[0];
      renderTraceDetail(current);
    } catch (_) {}
  }

  function renderTraceDetail(tr) {
    if (!tr) return;
    $("detReqId").textContent = tr.request_id || "-";
    $("detSessId").textContent = tr.session_id || "-";
    $("detStatus").textContent = tr.status || "-";
    $("detPlan").textContent = tr.planner
      ? `${tr.planner.selected_pattern} (auto=${tr.planner.recommended_pattern})`
      : "-";

    if (tr.degraded_mode) {
      $("degradedBanner").classList.remove("hidden");
    } else {
      $("degradedBanner").classList.add("hidden");
    }

    const strip = $("stageStrip");
    strip.innerHTML = "";
    (tr.steps || []).forEach((s) => {
      const span = document.createElement("span");
      span.className = `stage ${s.status || ""}`;
      span.textContent = `${s.name}: ${s.status}${s.detail ? " (" + s.detail + ")" : ""}`;
      strip.appendChild(span);
    });

    const t = tr.timing_ms || {};
    $("latStt").textContent = t.stt != null ? `${t.stt} ms` : "-";
    $("latPlan").textContent = t.planner != null ? `${t.planner} ms` : "-";
    $("latLlm").textContent = t.llm != null ? `${t.llm} ms` : "-";
    $("latTts").textContent = t.tts != null ? `${t.tts} ms` : "-";
    $("latOver").textContent = t.orchestrator_overhead != null ? `${t.orchestrator_overhead} ms` : "-";
    $("latE2e").textContent = t.end_to_end != null ? `${t.end_to_end} ms` : "-";

    const stt = tr.stt || {};
    const pl = tr.planner || {};
    $("sttOrigText").textContent = pl.original_stt_text || stt.original_stt_text || stt.text || "-";
    $("sttFixedText").textContent = pl.fixed_text || stt.text || "-";
    $("planReason").textContent = pl.reason || "-";
    $("sttVal").textContent = stt.validation_status || "-";
    const wBox = $("sttWarnings");
    wBox.innerHTML = "";
    (tr.warnings || []).forEach((w) => {
      const tag = document.createElement("span");
      tag.className = "tag";
      tag.textContent = w;
      wBox.appendChild(tag);
    });
    if (!(tr.warnings || []).length) wBox.textContent = "بدون هشدار";

    const llm = tr.llm || {};
    $("usedPattern").textContent = llm.pattern || "-";
    $("usedRoute").textContent = llm.route || "—";
    $("apiCalls").textContent = llm.usage?.api_calls ?? "-";
    $("tokenUsage").textContent = llm.usage?.input_tokens != null ? `${llm.usage.input_tokens} + ${llm.usage.output_tokens}` : "-";
    $("ttsModel").textContent = tr.tts?.model_info?.model || "-";
    $("llmText").textContent = llm.text || tr.clarification_text || tr.error_code || "-";
    $("toolCallsBox").textContent = JSON.stringify(llm.tool_calls || [], null, 2);

    const player = $("ttsAudioPlayer");
    if (tr.tts?.audio_url) {
      if (!player.src.endsWith(tr.tts.audio_url)) {
        player.src = tr.tts.audio_url;
      }
    } else {
      player.removeAttribute("src");
      player.load();
    }
  }

  async function sendAdminTurn(blob, filename, source) {
    if (!blob) return;
    $("selectedFileLabel").textContent = "در حال ارسال...";
    const form = new FormData();
    form.append("file", blob, filename);
    form.append("session_id", adminSessionId);
    form.append("pattern", selectedPattern);
    form.append("voice", $("adminVoiceSelect").value || "male");
    form.append("source", source);
    try {
      const resp = await fetch("/v1/voice/turn", { method: "POST", body: form });
      const data = await resp.json();
      if (data.request_id) selectedRequestId = data.request_id;
      $("selectedFileLabel").textContent = `انجام شد (${data.status || resp.status})`;
      await refreshTraces();
      await refreshHealth();
    } catch (err) {
      $("selectedFileLabel").textContent = "خطا: " + err.message;
    } finally {
      $("audioFileInput").value = "";
    }
  }

  document.querySelectorAll("#patternSelector .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#patternSelector .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      selectedPattern = btn.dataset.pattern;
    });
  });

  $("audioFileInput").addEventListener("change", (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    sendAdminTurn(file, file.name, "audio_file");
  });

  $("recordBtn").addEventListener("click", async () => {
    if (mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
      $("recordBtn").textContent = "شروع ضبط (ارسال فوری)";
      $("recordBtn").classList.remove("recording");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) audioChunks.push(e.data); };
      mediaRecorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunks, { type: mediaRecorder.mimeType || "audio/webm" });
        sendAdminTurn(blob, "admin_mic.webm", "microphone");
      };
      mediaRecorder.start();
      $("recordBtn").textContent = "توقف و ارسال فوری";
      $("recordBtn").classList.add("recording");
    } catch (err) {
      alert("خطای میکروفون: " + err.message);
    }
  });

  $("refreshAllBtn").addEventListener("click", () => {
    refreshHealth();
    refreshTraces();
  });

  setInterval(() => {
    if ($("autoRefreshChk").checked) {
      refreshHealth();
      refreshTraces();
    }
  }, 3000);

  refreshHealth();
  refreshTraces();
})();
