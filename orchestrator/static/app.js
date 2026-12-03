(() => {
  let sessionId = localStorage.getItem("voice_session_id") || newSessionId();
  let selectedPattern = "single_call";
  let pendingBlob = null;
  let pendingFilename = "mic.webm";
  let pendingSource = "audio_file";
  let mediaRecorder = null;
  let audioChunks = [];

  const $ = (id) => document.getElementById(id);

  function newSessionId() {
    const id = "sess-" + Math.random().toString(16).slice(2, 12);
    localStorage.setItem("voice_session_id", id);
    return id;
  }

  function updateSessionUI() {
    $("sessionIdDisplay").textContent = sessionId;
  }

  function setStage(stageName, stateClass) {
    document.querySelectorAll("#stageStrip .stage").forEach((el) => {
      if (stageName === "reset") {
        el.className = "stage";
      } else if (el.dataset.stage === stageName) {
        el.className = "stage " + stateClass;
      }
    });
  }

  async function refreshHealth() {
    try {
      const resp = await fetch("/v1/services/health");
      const data = await resp.json();
      setPill("orchestrator", data.orchestrator?.status || "ready", "");
      const svcs = data.services || {};
      ["stt", "llm", "tts"].forEach((name) => {
        const info = svcs[name] || {};
        const st = info.status || "unknown";
        const extra = info.url ? ` (${info.url})` : "";
        setPill(name, st, extra);
      });
    } catch (e) {
      setPill("orchestrator", "unreachable", "");
    }
  }

  function setPill(name, status, extra) {
    const el = document.querySelector(`.health-pill[data-svc="${name}"]`);
    if (!el) return;
    el.classList.remove("ok", "bad");
    el.classList.add(status === "ready" ? "ok" : "bad");
    el.querySelector("span").textContent = status + extra;
  }

  document.querySelectorAll("#patternSelector .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#patternSelector .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      selectedPattern = btn.dataset.pattern;
    });
  });

  $("newSessionBtn").addEventListener("click", () => {
    sessionId = newSessionId();
    updateSessionUI();
    $("conversationHistory").innerHTML = "";
  });

  $("refreshHealthBtn").addEventListener("click", refreshHealth);

  $("audioFileInput").addEventListener("change", (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    pendingBlob = file;
    pendingFilename = file.name;
    pendingSource = "audio_file";
    $("selectedFileLabel").textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
    $("sendBtn").disabled = false;
  });

  $("recordBtn").addEventListener("click", async () => {
    if (mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
      $("recordBtn").textContent = "شروع ضبط میکروفون";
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
        pendingBlob = new Blob(audioChunks, { type: mediaRecorder.mimeType || "audio/webm" });
        pendingFilename = "mic_recording.webm";
        pendingSource = "microphone";
        $("selectedFileLabel").textContent = `ضبط میکروفون (${(pendingBlob.size / 1024).toFixed(1)} KB)`;
        $("sendBtn").disabled = false;
      };
      mediaRecorder.start();
      $("recordBtn").textContent = "توقف ضبط";
      $("recordBtn").classList.add("recording");
    } catch (err) {
      alert("دسترسی به میکروفون امکان‌پذیر نیست: " + err.message);
    }
  });

  $("sendBtn").addEventListener("click", async () => {
    if (!pendingBlob) return;
    $("sendBtn").disabled = true;
    $("degradedBanner").classList.add("hidden");
    setStage("reset");
    setStage("upload", "active");

    const form = new FormData();
    form.append("file", pendingBlob, pendingFilename);
    form.append("session_id", sessionId);
    form.append("pattern", selectedPattern);
    form.append("source", pendingSource);

    try {
      setStage("upload", "done");
      setStage("stt", "active");
      const resp = await fetch("/v1/voice/turn", { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail));
      }

      sessionId = data.session_id || sessionId;
      localStorage.setItem("voice_session_id", sessionId);
      updateSessionUI();

      // Populate STT
      const stt = data.stt || {};
      $("sttText").textContent = stt.text || "(خالی)";
      $("sttValStatus").textContent = stt.validation_status || "-";
      const warnBox = $("sttWarnings");
      warnBox.innerHTML = "";
      (data.warnings || []).forEach((w) => {
        const span = document.createElement("span");
        span.className = "tag";
        span.textContent = w;
        warnBox.appendChild(span);
      });
      if (!(data.warnings || []).length) warnBox.textContent = "بدون هشدار";

      const dec = data.decision || {};
      $("decisionInfo").textContent = `${dec.action || "-"} (${dec.reason || "-"})`;
      setStage("stt", "done");
      setStage("decision", dec.action === "proceed_to_llm" ? "done" : "warn");

      // Populate LLM
      const llm = data.llm || {};
      $("usedPattern").textContent = llm.pattern || "-";
      $("usedRoute").textContent = llm.route || "—";
      $("apiCalls").textContent = llm.usage?.api_calls ?? "-";
      const inTok = llm.usage?.input_tokens;
      const outTok = llm.usage?.output_tokens;
      $("tokenUsage").textContent = inTok != null ? `${inTok} + ${outTok}` : "-";
      $("llmText").textContent = llm.text || data.clarification_text || "-";
      $("toolCallsBox").textContent = JSON.stringify(llm.tool_calls || [], null, 2);
      setStage("llm", llm.text ? (llm.status === "error" ? "warn" : "done") : "warn");

      // Populate TTS
      const tts = data.tts || {};
      const audioEl = $("ttsAudioPlayer");
      if (tts.audio_url) {
        audioEl.src = tts.audio_url;
        audioEl.play().catch(() => {});
        setStage("tts", "done");
      } else {
        audioEl.removeAttribute("src");
        audioEl.load();
        setStage("tts", "warn");
      }
      if (data.degraded_mode) {
        $("degradedBanner").classList.remove("hidden");
      }

      // Latencies
      const t = data.timing_ms || {};
      $("latStt").textContent = t.stt != null ? `${t.stt} ms` : "-";
      $("latLlm").textContent = t.llm != null ? `${t.llm} ms` : "-";
      $("latTts").textContent = t.tts != null ? `${t.tts} ms` : "-";
      $("latOver").textContent = t.orchestrator_overhead != null ? `${t.orchestrator_overhead} ms` : "-";
      $("latE2e").textContent = t.end_to_end != null ? `${t.end_to_end} ms` : "-";

      await loadSessionHistory();
      await refreshHealth();
    } catch (err) {
      alert("خطا در پردازش درخواست: " + err.message);
    } finally {
      $("sendBtn").disabled = false;
    }
  });

  async function loadSessionHistory() {
    try {
      const resp = await fetch(`/v1/sessions/${encodeURIComponent(sessionId)}`);
      const data = await resp.json();
      const box = $("conversationHistory");
      box.innerHTML = "";
      (data.messages || []).forEach((m) => {
        const div = document.createElement("div");
        div.className = "hist-item";
        const roleLabel = m.role === "user" ? "کاربر" : "دستیار";
        const meta = m.pattern ? ` [${m.pattern}${m.route ? ":" + m.route : ""}]` : "";
        div.innerHTML = `<span class="hist-role">${roleLabel}${meta}:</span> ${escapeHtml(m.content)}`;
        box.appendChild(div);
      });
    } catch (_) {}
  }

  function escapeHtml(str) {
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  updateSessionUI();
  refreshHealth();
  loadSessionHistory();
})();
