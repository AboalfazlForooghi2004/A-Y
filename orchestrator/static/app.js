(() => {
  let sessionId = localStorage.getItem("voice_session_id") || newSessionId();
  let mediaRecorder = null;
  let audioChunks = [];
  let isSending = false;

  const $ = (id) => document.getElementById(id);
  const employeeSessionUrl = "/v1/employee/session";
  const employeeSessionChangeKey = "voice_employee_session_change";

  window.addEventListener("storage", (event) => {
    if (event.key === employeeSessionChangeKey) window.location.reload();
  });

  function reloadEmployeeSession() {
    localStorage.setItem(employeeSessionChangeKey, String(Date.now()));
    window.location.reload();
  }

  function showEmployeeError(id, message) {
    const error = $(id);
    error.textContent = message;
    error.classList.toggle("hidden", !message);
  }

  $("employeeLogin").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("employeeLoginButton").disabled = true;
    showEmployeeError("employeeLoginError", "");
    try {
      const response = await fetch(employeeSessionUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ employee_id: $("employeeCode").value.trim() }),
      });
      if (response.ok) {
        reloadEmployeeSession();
        return;
      }
      showEmployeeError("employeeLoginError", response.status === 401 || response.status === 422
        ? "کد کارمندی معتبر نیست."
        : "سرویس ورود در دسترس نیست. دوباره تلاش کنید.");
    } catch {
      showEmployeeError("employeeLoginError", "ارتباط با سرویس ورود برقرار نشد.");
    } finally {
      $("employeeLoginButton").disabled = false;
    }
  });

  $("employeeLogout").addEventListener("click", async () => {
    $("employeeLogout").disabled = true;
    showEmployeeError("employeeLogoutError", "");
    try {
      const response = await fetch(employeeSessionUrl, { method: "DELETE" });
      if (!response.ok) throw new Error("Sign-out failed");
      reloadEmployeeSession();
    } catch {
      showEmployeeError("employeeLogoutError", "خروج انجام نشد. دوباره تلاش کنید.");
    } finally {
      $("employeeLogout").disabled = false;
    }
  });

  // Restore saved voice gender preference
  const savedVoice = localStorage.getItem("voice_gender") || "male";
  if ($("voiceSelect")) {
    $("voiceSelect").value = savedVoice;
    $("voiceSelect").addEventListener("change", () => {
      localStorage.setItem("voice_gender", $("voiceSelect").value);
    });
  }

  function newSessionId() {
    const id = "sess-" + Math.random().toString(16).slice(2, 12);
    localStorage.setItem("voice_session_id", id);
    return id;
  }

  function escapeHtml(str) {
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  function setStatus(text, state = "online") {
    $("statusText").textContent = text;
    $("statusDot").className = "dot " + state;
  }

  function hideEmptyState() {
    const empty = $("emptyState");
    if (empty) empty.classList.add("hidden");
  }

  function showEmptyState() {
    const empty = $("emptyState");
    if (empty) empty.classList.remove("hidden");
  }

  function scrollToBottom() {
    const container = $("chatMessages");
    container.scrollTop = container.scrollHeight;
  }

  function appendUserBubble(text) {
    hideEmptyState();
    const wrap = document.createElement("div");
    wrap.className = "msg-row user";
    wrap.innerHTML = `
      <div class="bubble user-bubble">
        <div class="bubble-text">${escapeHtml(text || "پیام صوتی")}</div>
      </div>
    `;
    $("chatMessages").appendChild(wrap);
    scrollToBottom();
    return wrap;
  }

  function revealSpokenReply(element, text) {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const characters = typeof Intl.Segmenter === "function"
      ? Array.from(new Intl.Segmenter("fa").segment(text), ({ segment }) => segment)
      : Array.from(text);
    const duration = Math.min(2800, Math.max(450, characters.length * 22));
    const visibleText = document.createElement("span");
    const fullText = document.createElement("span");
    visibleText.setAttribute("aria-hidden", "true");
    visibleText.className = "bubble-text-revealing";
    fullText.className = "bubble-text-accessible";
    fullText.textContent = text;
    element.replaceChildren(fullText, visibleText);

    const container = $("chatMessages");
    let startedAt;
    let displayed = 0;

    function revealFrame(now) {
      if (!element.isConnected) return;
      startedAt ??= now;
      const progress = Math.min(1, (now - startedAt) / duration);
      const count = Math.max(1, Math.ceil(progress * characters.length));
      const atBottom = container.scrollHeight - container.scrollTop - container.clientHeight < 20;

      if (progress === 1) {
        element.textContent = text;
      } else {
        if (count !== displayed) {
          visibleText.textContent = characters.slice(0, count).join("");
          displayed = count;
        }
        requestAnimationFrame(revealFrame);
      }
      if (atBottom) scrollToBottom();
    }

    requestAnimationFrame(revealFrame);
  }

  function appendAssistantBubble(text, audioUrl = null, note = null, autoPlay = false) {
    hideEmptyState();
    const wrap = document.createElement("div");
    wrap.className = "msg-row assistant";
    const bubble = document.createElement("div");
    bubble.className = "bubble assistant-bubble";

    const textEl = document.createElement("div");
    textEl.className = "bubble-text";
    const reply = text || "پاسخی دریافت نشد.";
    textEl.textContent = reply;
    bubble.appendChild(textEl);

    if (audioUrl) {
      const audio = document.createElement("audio");
      audio.controls = true;
      audio.className = "bubble-audio";
      audio.src = audioUrl;
      bubble.appendChild(audio);
      if (autoPlay) {
        audio.play().catch(() => {});
      }
    }

    if (note) {
      const noteEl = document.createElement("div");
      noteEl.className = "bubble-note";
      noteEl.textContent = note;
      bubble.appendChild(noteEl);
    }

    wrap.appendChild(bubble);
    $("chatMessages").appendChild(wrap);
    if (audioUrl && autoPlay) revealSpokenReply(textEl, reply);
    scrollToBottom();
    return wrap;
  }

  function appendTypingBubble() {
    hideEmptyState();
    const wrap = document.createElement("div");
    wrap.className = "msg-row assistant";
    wrap.innerHTML = `
      <div class="bubble assistant-bubble typing-bubble">
        <span>در حال گوش دادن و پاسخ‌گویی...</span>
      </div>
    `;
    $("chatMessages").appendChild(wrap);
    scrollToBottom();
    return wrap;
  }

  async function sendAudioTurn(blob, filename, source) {
    if (!blob || isSending) return;
    isSending = true;
    $("recordBtn").disabled = true;
    $("audioFileInput").disabled = true;
    setStatus("در حال پردازش...", "busy");

    const voice = ($("voiceSelect") && $("voiceSelect").value) || "male";
    const userBubble = appendUserBubble("🎤 پیام صوتی ارسال شد...");
    const typingBubble = appendTypingBubble();

    const form = new FormData();
    form.append("file", blob, filename);
    form.append("session_id", sessionId);
    form.append("pattern", "auto");
    form.append("voice", voice);
    form.append("source", source);

    try {
      const resp = await fetch("/v1/voice/turn", { method: "POST", body: form });
      if (resp.status === 401) {
        window.location.reload();
        return;
      }
      const data = await resp.json();
      typingBubble.remove();

      if (!resp.ok) {
        const msg = typeof data.detail === "string" ? data.detail : "متأسفانه خطایی رخ داد.";
        appendAssistantBubble(msg, null, null);
        setStatus("آماده گفتگو", "online");
        return;
      }

      sessionId = data.session_id || sessionId;
      localStorage.setItem("voice_session_id", sessionId);

      const userText = (data.planner && data.planner.fixed_text) || (data.stt && data.stt.text) || "پیام صوتی";
      userBubble.querySelector(".bubble-text").textContent = userText;

      const replyText = (data.llm && data.llm.text) || data.clarification_text || "پاسخی دریافت نشد.";
      const audioUrl = (data.tts && data.tts.audio_url) ? data.tts.audio_url : null;
      const note = (data.degraded_mode && !audioUrl) ? "پخش صوتی موقتاً در دسترس نیست." : null;

      appendAssistantBubble(replyText, audioUrl, note, Boolean(audioUrl));
      setStatus("آماده گفتگو", "online");
    } catch (_) {
      typingBubble.remove();
      appendAssistantBubble("ارتباط با سرور برقرار نشد.", null, null);
      setStatus("قطع ارتباط", "warn");
    } finally {
      isSending = false;
      $("recordBtn").disabled = false;
      $("audioFileInput").disabled = false;
      $("audioFileInput").value = "";
    }
  }

  $("newChatBtn").addEventListener("click", () => {
    sessionId = newSessionId();
    const box = $("chatMessages");
    box.querySelectorAll(".msg-row").forEach((n) => n.remove());
    showEmptyState();
  });

  $("audioFileInput").addEventListener("change", (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    sendAudioTurn(file, file.name, "audio_file");
  });

  $("recordBtn").addEventListener("click", async () => {
    if (mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
      $("recordBtn").classList.remove("recording");
      $("recordBtnLabel").textContent = "ضبط صدا و ارسال فوری";
      return;
    }
    if (isSending) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunks.push(e.data);
      };
      mediaRecorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunks, { type: mediaRecorder.mimeType || "audio/webm" });
        // Instantly send when done speaking!
        sendAudioTurn(blob, "mic_recording.webm", "microphone");
      };
      mediaRecorder.start();
      $("recordBtn").classList.add("recording");
      $("recordBtnLabel").textContent = "توقف و ارسال فوری";
      setStatus("در حال ضبط صدا...", "busy");
    } catch (err) {
      alert("دسترسی به میکروفون امکان‌پذیر نیست: " + err.message);
    }
  });

  async function restoreHistory() {
    try {
      const resp = await fetch(`/v1/sessions/${encodeURIComponent(sessionId)}`);
      if (!resp.ok) return;
      const data = await resp.json();
      const msgs = data.messages || [];
      if (!msgs.length) return;
      msgs.forEach((m) => {
        if (m.role === "user") {
          appendUserBubble(m.content);
        } else {
          appendAssistantBubble(m.content, null, null, false);
        }
      });
    } catch (_) {}
  }

  async function loadEmployee() {
    try {
      const response = await fetch(employeeSessionUrl);
      if (response.status === 401) {
        setStatus("کد کارمندی را وارد کنید");
        return;
      }
      if (!response.ok) throw new Error("Employee profile unavailable");
      const profile = await response.json();
      $("employeeName").textContent = profile.full_name;
      $("employeeRole").textContent = `${profile.role} · ${profile.department}`;
      $("employeeProfileCode").textContent = profile.employee_id;
      $("employeeManager").textContent = profile.manager_name;
      $("employeeLeave").textContent = `${profile.remaining_leave_days.toLocaleString("fa-IR")} روز`;
      $("employeeLogin").classList.add("hidden");
      for (const id of ["employeeProfile", "employeeActions", "employeeComposer", "emptyState"]) {
        $(id).classList.remove("hidden");
      }
      setStatus("آماده گفتگو");
      await restoreHistory();
    } catch {
      setStatus("سرویس ورود در دسترس نیست", "warn");
      showEmployeeError("employeeLoginError", "بارگذاری حساب انجام نشد. دوباره تلاش کنید.");
    } finally {
      $("employeeLoginButton").disabled = false;
    }
  }

  loadEmployee();
})();
