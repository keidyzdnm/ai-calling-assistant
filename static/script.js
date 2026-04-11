/**
 * NovaVoice — Real-Time Voice AI Agent (Frontend Controller)
 * ============================================================
 * WebSocket-driven voice pipeline with:
 *  - Real-time audio recording + waveform visualization
 *  - Streaming STT → LLM → TTS pipeline
 *  - Interrupt handling (user can stop AI mid-speech)
 *  - Conversation memory display
 *  - Function calling UI feedback
 *  - Call script selection
 *  - Text input fallback
 */

// ─── DOM References ─────────────────────────────────────────────
const conversationScroll = document.getElementById('conversationScroll');
const welcomeState = document.getElementById('welcomeState');
const statusPill = document.getElementById('statusPill');
const statusLabel = document.getElementById('statusLabel');
const micBtn = document.getElementById('micBtn');
const interruptBtn = document.getElementById('interruptBtn');
const textInput = document.getElementById('textInput');
const sendTextBtn = document.getElementById('sendTextBtn');
const scriptSelector = document.getElementById('scriptSelector');
const sessionStatus = document.getElementById('sessionStatus');
const turnCount = document.getElementById('turnCount');
const sessionIdEl = document.getElementById('sessionId');
const agentBadge = document.getElementById('agentBadge');
const pastSessionsEl = document.getElementById('pastSessions');
const newSessionBtn = document.getElementById('newSessionBtn');
const clearChatBtn = document.getElementById('clearChatBtn');
const sidebarToggle = document.getElementById('sidebarToggle');
const sidebar = document.getElementById('sidebar');
const waveformContainer = document.getElementById('waveformContainer');
const waveformCanvas = document.getElementById('waveformCanvas');

// ─── State ──────────────────────────────────────────────────────
let ws = null;
let isRecording = false;
let isSpeaking = false;
let isProcessing = false;
let mediaRecorder = null;
let audioChunks = [];
let audioContext = null;
let analyserNode = null;
let micStream = null;
let currentAudio = null;
let turnCounter = 0;
let currentSessionId = null;
let currentScriptKey = 'general_assistant';
let scripts = [];
let animFrameId = null;

// ─── Audio Context for Playback ─────────────────────────────────
let playbackCtx = null;

function getPlaybackContext() {
    if (!playbackCtx) {
        playbackCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 24000 });
    }
    return playbackCtx;
}

// ─── Initialize ─────────────────────────────────────────────────
window.addEventListener('load', async () => {
    await loadScripts();
    await loadPastSessions();
    startNewSession();
});

// ─── Script Loading ─────────────────────────────────────────────
async function loadScripts() {
    try {
        const res = await fetch('/api/scripts');
        scripts = await res.json();
        renderScriptCards();
    } catch (e) {
        console.error('Failed to load scripts:', e);
    }
}

function renderScriptCards() {
    scriptSelector.innerHTML = '';
    scripts.forEach(script => {
        const card = document.createElement('div');
        card.className = `script-card ${script.key === currentScriptKey ? 'active' : ''}`;
        card.innerHTML = `
            <div class="script-icon">${script.icon}</div>
            <div class="script-info">
                <div class="script-name">${script.name}</div>
                <div class="script-desc">${script.description}</div>
            </div>
        `;
        card.addEventListener('click', () => selectScript(script.key));
        scriptSelector.appendChild(card);
    });
}

function selectScript(key) {
    currentScriptKey = key;
    renderScriptCards();
    const script = scripts.find(s => s.key === key);
    if (script) {
        agentBadge.querySelector('.agent-icon').textContent = script.icon;
        agentBadge.querySelector('.agent-name').textContent = script.name;
    }
    // Start new session with selected script
    startNewSession();
}

// ─── Session Management ─────────────────────────────────────────
function generateSessionId() {
    return `s_${Date.now()}_${Math.random().toString(36).substr(2, 5)}`;
}

function startNewSession() {
    currentSessionId = generateSessionId();
    turnCounter = 0;

    // Clear conversation
    conversationScroll.innerHTML = '';
    welcomeState.classList.remove('hidden');
    conversationScroll.appendChild(welcomeState);

    sessionIdEl.textContent = currentSessionId.substring(0, 16) + '…';
    turnCount.textContent = '0';

    // Connect/reconnect WebSocket
    connectWebSocket();
}

async function loadPastSessions() {
    try {
        const res = await fetch('/api/sessions');
        const sessions = await res.json();
        pastSessionsEl.innerHTML = '';
        sessions.slice(0, 10).forEach(session => {
            const item = document.createElement('div');
            item.className = 'past-session-item';
            item.innerHTML = `
                <div class="past-session-name">${session.script_name}</div>
                <div class="past-session-preview">${session.preview || 'Empty session'}</div>
                <div class="past-session-meta">
                    <span>${session.turn_count} turns</span>
                    <span>${formatTime(session.created_at)}</span>
                </div>
            `;
            item.addEventListener('click', () => loadSession(session.session_id));
            pastSessionsEl.appendChild(item);
        });
    } catch (e) {
        console.error('Failed to load sessions:', e);
    }
}

async function loadSession(sessionId) {
    try {
        const res = await fetch(`/api/sessions/${sessionId}`);
        const data = await res.json();
        if (data.error) return;

        // Clear and replay messages
        conversationScroll.innerHTML = '';
        welcomeState.classList.add('hidden');

        data.conversation.forEach(entry => {
            appendMessage(entry.text, entry.role, new Date(entry.timestamp));
        });

        turnCounter = data.turn_count;
        turnCount.textContent = turnCounter;
    } catch (e) {
        console.error('Failed to load session:', e);
    }
}

// ─── WebSocket Connection ───────────────────────────────────────
function connectWebSocket() {
    if (ws && ws.readyState <= 1) {
        ws.close();
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(`${protocol}//${window.location.host}/ws/voice`);

    ws.onopen = () => {
        updateSessionStatus('online', 'Connected');
        // Initialize session
        ws.send(JSON.stringify({
            type: 'start',
            session_id: currentSessionId,
            script_key: currentScriptKey,
        }));
    };

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        handleWSMessage(msg);
    };

    ws.onclose = () => {
        updateSessionStatus('offline', 'Disconnected');
        // Auto-reconnect after 3s
        setTimeout(() => {
            if (!ws || ws.readyState > 1) {
                connectWebSocket();
            }
        }, 3000);
    };

    ws.onerror = (err) => {
        console.error('WebSocket error:', err);
        updateSessionStatus('offline', 'Error');
    };
}

function handleWSMessage(msg) {
    switch (msg.type) {
        case 'status':
            handleStatusUpdate(msg.status, msg);
            break;

        case 'transcription':
            appendMessage(msg.text, 'user');
            hideWelcome();
            turnCounter++;
            turnCount.textContent = turnCounter;
            break;

        case 'response_text':
            removeTypingIndicator();
            appendMessage(msg.text, 'assistant');
            turnCounter++;
            turnCount.textContent = turnCounter;
            break;

        case 'audio_chunk':
            playAudioChunk(msg.data, msg.sample_rate || 24000);
            break;

        case 'tool_call':
            appendToolCall(msg.name, msg.args);
            break;

        case 'tool_result':
            appendSystemMessage(`Tool "${msg.name}" completed.`);
            break;

        case 'error':
            removeTypingIndicator();
            appendSystemMessage(`⚠️ ${msg.message}`);
            setStatus('ready', 'Ready');
            isProcessing = false;
            break;
    }
}

function handleStatusUpdate(status, msg) {
    switch (status) {
        case 'connected':
            updateSessionStatus('online', 'Connected');
            if (msg.session_id) {
                currentSessionId = msg.session_id;
                sessionIdEl.textContent = currentSessionId.substring(0, 16) + '…';
            }
            appendSystemMessage(`Connected as ${msg.script || 'Voice Assistant'}`);
            break;

        case 'transcribing':
            setStatus('thinking', 'Transcribing');
            showTypingIndicator();
            break;

        case 'thinking':
            setStatus('thinking', 'Thinking');
            break;

        case 'generating_audio':
            setStatus('thinking', 'Generating Voice');
            break;

        case 'speaking':
            setStatus('speaking', 'Speaking');
            isSpeaking = true;
            document.body.classList.add('speaking');
            interruptBtn.classList.remove('hidden');
            break;

        case 'interrupted':
            stopCurrentAudio();
            setStatus('ready', 'Interrupted');
            isSpeaking = false;
            document.body.classList.remove('speaking');
            interruptBtn.classList.add('hidden');
            appendSystemMessage('⏹ Response interrupted');
            break;

        case 'silence_detected':
            setStatus('ready', 'No speech detected');
            isProcessing = false;
            break;
    }
}

// ─── Audio Recording ────────────────────────────────────────────
async function startRecording() {
    try {
        micStream = await navigator.mediaDevices.getUserMedia({
            audio: {
                sampleRate: 16000,
                channelCount: 1,
                echoCancellation: true,
                noiseSuppression: true,
                autoGainControl: true,
            }
        });

        // Setup analyser for waveform
        audioContext = new (window.AudioContext || window.webkitAudioContext)();
        const source = audioContext.createMediaStreamSource(micStream);
        analyserNode = audioContext.createAnalyser();
        analyserNode.fftSize = 256;
        source.connect(analyserNode);

        // Start recorder
        mediaRecorder = new MediaRecorder(micStream, {
            mimeType: MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
                ? 'audio/webm;codecs=opus'
                : 'audio/webm',
        });

        audioChunks = [];
        mediaRecorder.ondataavailable = (e) => {
            if (e.data.size > 0) audioChunks.push(e.data);
        };

        mediaRecorder.onstop = async () => {
            const blob = new Blob(audioChunks, { type: mediaRecorder.mimeType });
            audioChunks = [];
            await sendAudioToWS(blob);
        };

        mediaRecorder.start();
        isRecording = true;

        // UI Updates
        micBtn.classList.add('recording');
        document.body.classList.add('recording');
        setStatus('recording', 'Listening');
        updateSessionStatus('recording', 'Recording');
        waveformContainer.classList.add('active');
        drawWaveform();

        // If AI is speaking, send interrupt
        if (isSpeaking) {
            sendInterrupt();
        }

    } catch (e) {
        console.error('Mic error:', e);
        appendSystemMessage('⚠️ Microphone access denied. Please grant permission.');
    }
}

function stopRecording() {
    if (mediaRecorder && mediaRecorder.state === 'recording') {
        mediaRecorder.stop();
    }
    if (micStream) {
        micStream.getTracks().forEach(t => t.stop());
        micStream = null;
    }
    if (audioContext) {
        audioContext.close().catch(() => {});
        audioContext = null;
    }
    if (animFrameId) {
        cancelAnimationFrame(animFrameId);
        animFrameId = null;
    }

    isRecording = false;
    micBtn.classList.remove('recording');
    document.body.classList.remove('recording');
    waveformContainer.classList.remove('active');
    isProcessing = true;
    updateSessionStatus('thinking', 'Processing');
}

async function sendAudioToWS(blob) {
    if (!ws || ws.readyState !== WebSocket.OPEN) {
        appendSystemMessage('⚠️ WebSocket not connected. Reconnecting...');
        connectWebSocket();
        return;
    }

    hideWelcome();

    const reader = new FileReader();
    reader.onload = () => {
        const base64 = reader.result.split(',')[1];
        ws.send(JSON.stringify({
            type: 'audio',
            data: base64,
            mime_type: mediaRecorder ? mediaRecorder.mimeType : 'audio/webm',
        }));
    };
    reader.readAsDataURL(blob);
}

// ─── Audio Playback (PCM -> WAV in browser) ─────────────────────
function playAudioChunk(base64Data, sampleRate) {
    try {
        const ctx = getPlaybackContext();
        const raw = atob(base64Data);
        const bytes = new Uint8Array(raw.length);
        for (let i = 0; i < raw.length; i++) {
            bytes[i] = raw.charCodeAt(i);
        }

        // Convert 16-bit PCM to Float32 for Web Audio
        const pcm16 = new Int16Array(bytes.buffer);
        const audioBuffer = ctx.createBuffer(1, pcm16.length, sampleRate);
        const channel = audioBuffer.getChannelData(0);
        for (let i = 0; i < pcm16.length; i++) {
            channel[i] = pcm16[i] / 32768.0;
        }

        const source = ctx.createBufferSource();
        source.buffer = audioBuffer;
        source.connect(ctx.destination);
        source.start();

        currentAudio = source;

        source.onended = () => {
            isSpeaking = false;
            document.body.classList.remove('speaking');
            interruptBtn.classList.add('hidden');
            setStatus('ready', 'Ready');
            isProcessing = false;
            currentAudio = null;
            loadPastSessions(); // Refresh sidebar
        };

    } catch (e) {
        console.error('Playback error:', e);
        // Fallback: create a wav blob and use Audio element
        fallbackPlayAudio(base64Data, sampleRate);
    }
}

function fallbackPlayAudio(base64Data, sampleRate) {
    const raw = atob(base64Data);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) {
        bytes[i] = raw.charCodeAt(i);
    }

    // Build WAV header
    const numChannels = 1;
    const bitsPerSample = 16;
    const byteRate = sampleRate * numChannels * bitsPerSample / 8;
    const blockAlign = numChannels * bitsPerSample / 8;
    const dataLength = bytes.length;
    const buffer = new ArrayBuffer(44 + dataLength);
    const view = new DataView(buffer);

    // RIFF header
    writeString(view, 0, 'RIFF');
    view.setUint32(4, 36 + dataLength, true);
    writeString(view, 8, 'WAVE');
    writeString(view, 12, 'fmt ');
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, numChannels, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, byteRate, true);
    view.setUint16(32, blockAlign, true);
    view.setUint16(34, bitsPerSample, true);
    writeString(view, 36, 'data');
    view.setUint32(40, dataLength, true);

    const wavBytes = new Uint8Array(buffer);
    wavBytes.set(bytes, 44);

    const blob = new Blob([wavBytes], { type: 'audio/wav' });
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);

    currentAudio = audio;
    audio.play().catch(e => console.error('Fallback play error:', e));

    audio.onended = () => {
        isSpeaking = false;
        document.body.classList.remove('speaking');
        interruptBtn.classList.add('hidden');
        setStatus('ready', 'Ready');
        isProcessing = false;
        currentAudio = null;
        URL.revokeObjectURL(url);
        loadPastSessions();
    };
}

function writeString(view, offset, string) {
    for (let i = 0; i < string.length; i++) {
        view.setUint8(offset + i, string.charCodeAt(i));
    }
}

function stopCurrentAudio() {
    if (currentAudio) {
        try {
            if (currentAudio.stop) currentAudio.stop(); // BufferSource
            if (currentAudio.pause) { currentAudio.pause(); currentAudio.currentTime = 0; } // Audio element
        } catch (e) { /* ignore */ }
        currentAudio = null;
    }
    isSpeaking = false;
    document.body.classList.remove('speaking');
}

// ─── Waveform Visualizer ────────────────────────────────────────
function drawWaveform() {
    if (!analyserNode || !isRecording) return;

    const canvas = waveformCanvas;
    const ctx = canvas.getContext('2d');
    const bufferLength = analyserNode.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);

    function draw() {
        if (!isRecording) return;
        animFrameId = requestAnimationFrame(draw);

        analyserNode.getByteFrequencyData(dataArray);

        const width = canvas.width;
        const height = canvas.height;
        ctx.clearRect(0, 0, width, height);

        const barWidth = (width / bufferLength) * 2;
        let x = 0;

        for (let i = 0; i < bufferLength; i++) {
            const val = dataArray[i] / 255;
            const barHeight = val * height * 0.85;

            // Gradient colors
            const hue = 240 + (i / bufferLength) * 120; // indigo → emerald
            const saturation = 70 + val * 30;
            const lightness = 50 + val * 20;

            ctx.fillStyle = `hsla(${hue}, ${saturation}%, ${lightness}%, ${0.6 + val * 0.4})`;

            const yPos = (height - barHeight) / 2;
            ctx.beginPath();
            ctx.roundRect(x, yPos, barWidth - 1, barHeight, 2);
            ctx.fill();

            x += barWidth;
        }
    }

    draw();
}

// ─── UI Helpers ─────────────────────────────────────────────────
function appendMessage(text, role, timestamp = new Date()) {
    const group = document.createElement('div');
    group.className = `message-group ${role}`;

    const avatarEmoji = role === 'user' ? '🧑' : '🤖';
    const roleName = role === 'user' ? 'You' : 'Nova';

    group.innerHTML = `
        <div class="msg-avatar">${avatarEmoji}</div>
        <div class="msg-content">
            <div class="msg-meta">
                <span class="msg-role">${roleName}</span>
                <span class="msg-time">${formatTimestamp(timestamp)}</span>
            </div>
            <div class="msg-bubble">${escapeHtml(text)}</div>
        </div>
    `;

    conversationScroll.appendChild(group);
    scrollToBottom();
}

function appendSystemMessage(text) {
    const group = document.createElement('div');
    group.className = 'message-group system';
    group.innerHTML = `
        <div class="msg-content">
            <div class="msg-bubble">${text}</div>
        </div>
    `;
    conversationScroll.appendChild(group);
    scrollToBottom();
}

function appendToolCall(name, args) {
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML = `
        <div class="tool-icon">🔧</div>
        <div class="tool-info">
            <div class="tool-name">Calling: ${escapeHtml(name)}</div>
            <div class="tool-args">${escapeHtml(JSON.stringify(args))}</div>
        </div>
    `;
    conversationScroll.appendChild(card);
    scrollToBottom();
}

function showTypingIndicator() {
    removeTypingIndicator();
    const indicator = document.createElement('div');
    indicator.className = 'typing-indicator';
    indicator.id = 'typingIndicator';
    indicator.innerHTML = `
        <div class="msg-avatar" style="background:rgba(129,140,248,0.12);border:1px solid rgba(129,140,248,0.2);">🤖</div>
        <div class="typing-dots">
            <div class="typing-dot"></div>
            <div class="typing-dot"></div>
            <div class="typing-dot"></div>
        </div>
    `;
    conversationScroll.appendChild(indicator);
    scrollToBottom();
}

function removeTypingIndicator() {
    const el = document.getElementById('typingIndicator');
    if (el) el.remove();
}

function hideWelcome() {
    welcomeState.classList.add('hidden');
}

function setStatus(state, label) {
    statusPill.className = `status-pill ${state}`;
    statusLabel.textContent = label;
}

function updateSessionStatus(state, label) {
    const dot = sessionStatus.querySelector('.status-dot');
    dot.className = `status-dot ${state}`;
    sessionStatus.innerHTML = '';
    sessionStatus.appendChild(dot);
    sessionStatus.appendChild(document.createTextNode(' ' + label));
}

function scrollToBottom() {
    requestAnimationFrame(() => {
        conversationScroll.scrollTop = conversationScroll.scrollHeight;
    });
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatTimestamp(date) {
    if (typeof date === 'string') date = new Date(date);
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatTime(isoString) {
    const d = new Date(isoString);
    const now = new Date();
    const diff = now - d;
    if (diff < 60000) return 'Just now';
    if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
    return d.toLocaleDateString();
}

// ─── Interrupt ──────────────────────────────────────────────────
function sendInterrupt() {
    stopCurrentAudio();
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: 'interrupt' }));
    }
    isSpeaking = false;
    interruptBtn.classList.add('hidden');
    setStatus('ready', 'Ready');
}

// ─── Event Listeners ────────────────────────────────────────────

// Mic button toggle
micBtn.addEventListener('click', async () => {
    // Unlock audio context on first interaction
    try { getPlaybackContext().resume(); } catch (e) {}

    if (isProcessing && !isRecording) return; // Don't allow during processing

    if (!isRecording) {
        await startRecording();
    } else {
        stopRecording();
    }
});

// Interrupt button
interruptBtn.addEventListener('click', () => {
    sendInterrupt();
});

// Text input
textInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendTextMessage();
    }
});

sendTextBtn.addEventListener('click', () => {
    sendTextMessage();
});

function sendTextMessage() {
    const text = textInput.value.trim();
    if (!text) return;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
        appendSystemMessage('⚠️ Not connected. Please wait...');
        return;
    }

    hideWelcome();

    // Display immediately
    appendMessage(text, 'user');
    turnCounter++;
    turnCount.textContent = turnCounter;

    ws.send(JSON.stringify({ type: 'text', data: text }));
    textInput.value = '';

    setStatus('thinking', 'Thinking');
    showTypingIndicator();

    // Interrupt if AI is speaking
    if (isSpeaking) {
        sendInterrupt();
    }
}

// New session button
newSessionBtn.addEventListener('click', () => {
    startNewSession();
});

// Clear chat
clearChatBtn.addEventListener('click', () => {
    conversationScroll.innerHTML = '';
    welcomeState.classList.remove('hidden');
    conversationScroll.appendChild(welcomeState);
    turnCounter = 0;
    turnCount.textContent = '0';
    startNewSession();
});

// Sidebar toggle
sidebarToggle.addEventListener('click', () => {
    sidebar.classList.toggle('collapsed');
    sidebar.classList.toggle('open');
});

// Keyboard shortcut: Space to toggle mic
document.addEventListener('keydown', (e) => {
    // Only if no input is focused
    if (document.activeElement === textInput) return;

    if (e.code === 'Space' && !e.repeat) {
        e.preventDefault();
        micBtn.click();
    }
    if (e.code === 'Escape' && isSpeaking) {
        sendInterrupt();
    }
});
