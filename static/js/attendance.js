(function(){
	const video = document.getElementById('video');
	const imgFallback = document.getElementById('video-fallback');
	const canvas = document.getElementById('canvas');
	const overlay = document.getElementById('overlay');
	const statusEl = document.getElementById('status');
	const currentTimeEl = document.getElementById('current-time');
	const sessionInfoEl = document.getElementById('session-info');
	
	// Simple debug panel appended to the status area
	let debugPanel = null;
	const listEl = document.getElementById('recognized');
	const checkInBtn = document.getElementById('check-in');
	const checkOutBtn = document.getElementById('check-out');
	const startBtn = document.getElementById('start-camera');
	const stopBtn = document.getElementById('stop-camera');

	let stream;
	let timerId;
	let clockTimer;
	let activeSessionsTimer;
	let presentStudents = new Set();
	let cameraReady = false;
	let usingFallback = false;
	let currentMode = 'check_in';
	let currentClass = null; // Currently selected exam session
	let currentSession = null; // For compatibility
	let activeSessions = []; // Store active sessions
	let debugState = { cameraReady: false, usingFallback: false, timerRunning: false, currentSession: null };

	// Initialize the clock
	function updateClock() {
		const now = new Date();
		currentTimeEl.textContent = now.toLocaleTimeString();
	}

	// Start the clock
	updateClock();
	clockTimer = setInterval(updateClock, 1000);

	function updateSessionInfo() {
		if (!currentClass) {
			sessionInfoEl.textContent = 'No session selected';
			return;
		}
		sessionInfoEl.textContent = `Active Session: ${currentClass} | ${presentStudents.size} students checked in`;
	}

	function startSession(className) {
		currentClass = className;
		presentStudents.clear();
		updateSessionInfo();
	}

	function endSession() {
		currentClass = null;
		presentStudents.clear();
		updateSessionInfo();
	}

	// Load and display active sessions
	async function loadActiveSessions() {
		try {
			const res = await fetch('/api/active-sessions');
			const json = await res.json();
			
			const sessionsList = document.getElementById('active-sessions-list');
			const sessionSelect = document.getElementById('class-select');
			
			if (json.ok && json.active_sessions && json.active_sessions.length > 0) {
				activeSessions = json.active_sessions;
				
				// Display active sessions in the info card
				sessionsList.innerHTML = '';
				json.active_sessions.forEach(session => {
					const sessionDiv = document.createElement('div');
					sessionDiv.className = 'alert alert-success mb-2';
					sessionDiv.innerHTML = `
						<div class="d-flex justify-content-between align-items-center">
							<div>
								<strong>${session.class_name}</strong>
								<br>
								<small>
									<i class="fas fa-clock"></i> ${session.start_time} - ${session.end_time}
									<span class="ms-2"><i class="fas fa-calendar"></i> ${session.date}</span>
								</small>
							</div>
							<span class="badge bg-success">Active Now</span>
						</div>
					`;
					sessionsList.appendChild(sessionDiv);
				});
				
				// Populate the select dropdown with active sessions only
				sessionSelect.innerHTML = '<option value="">-- Select an active session --</option>';
				json.active_sessions.forEach(session => {
					const option = document.createElement('option');
					option.value = session.class_name;
					option.textContent = `${session.class_name} (${session.start_time} - ${session.end_time})`;
					sessionSelect.appendChild(option);
				});
				
				// Auto-select if only one session is active and no session is currently selected
				if (json.active_sessions.length === 1 && !currentSession) {
					sessionSelect.value = json.active_sessions[0].class_name;
					const event = new Event('change');
					sessionSelect.dispatchEvent(event);
				}
				
				console.log(`✅ ${json.active_sessions.length} active session(s) loaded`);
			} else {
				// No active sessions
				sessionsList.innerHTML = `
					<div class="alert alert-warning mb-0">
						<i class="fas fa-info-circle"></i> No sessions are currently active. 
						Sessions become active automatically during their scheduled time.
					</div>
				`;
				sessionSelect.innerHTML = '<option value="">-- No active sessions at this time --</option>';
				
				// Clear current session if it's no longer active
				if (currentSession) {
					const stillActive = false;
					if (!stillActive) {
						console.log('⚠️ Current session is no longer active');
						endSession();
						sessionSelect.value = '';
					}
				}
			}
		} catch (err) {
			console.error('Failed to load active sessions:', err);
			const sessionsList = document.getElementById('active-sessions-list');
			sessionsList.innerHTML = `
				<div class="alert alert-danger mb-0">
					<i class="fas fa-exclamation-triangle"></i> Failed to load active sessions. 
					Please refresh the page.
				</div>
			`;
		}
	}

	// Track recognized students
	function addToPresent(studentId) {
		presentStudents.add(studentId);
		updateSessionInfo();
	}

	function ensureMediaDevices(){
		if (navigator.mediaDevices === undefined) {
			navigator.mediaDevices = {};
		}
		if (navigator.mediaDevices.getUserMedia === undefined) {
			navigator.mediaDevices.getUserMedia = function(constraints) {
				const getUserMedia = navigator.getUserMedia || navigator.webkitGetUserMedia || navigator.mozGetUserMedia || navigator.msGetUserMedia;
				if (!getUserMedia) {
					const userAgent = navigator.userAgent || '';
					const isIE = /MSIE|Trident/.test(userAgent);
					const isOldBrowser = !window.Promise || !window.fetch;
					let msg = 'getUserMedia is not supported in this browser. ';
					if (isIE) {
						msg += 'Internet Explorer is not supported. Please use Chrome, Edge, Firefox, or Safari.';
					} else if (isOldBrowser) {
						msg += 'Your browser is too old. Please update to a modern browser.';
					} else if (location.protocol === 'file:') {
						msg += 'File:// URLs are not supported. Please use http://localhost:5000 or https://';
					} else if (location.protocol !== 'https:' && location.hostname !== 'localhost' && location.hostname !== '127.0.0.1') {
						msg += 'Camera access requires HTTPS or localhost. Please use https:// or run on localhost.';
					} else {
						msg += 'Please use Chrome, Edge, Firefox, or Safari.';
					}
					return Promise.reject(new Error(msg));
				}
				return new Promise((resolve, reject) => getUserMedia.call(navigator, constraints, resolve, reject));
			};
		}
	}

	function setStatus(text, isError = false){ 
		statusEl.textContent = text;
		
		// Remove any existing error alerts
		const statusCard = statusEl.closest('.card-body');
		const existingAlert = statusCard?.querySelector('.alert');
		if (existingAlert) {
			existingAlert.remove();
		}

		// If this is an error, show it prominently
		if (isError && statusCard) {
			const alert = document.createElement('div');
			alert.className = 'alert alert-warning mt-2';
			alert.innerHTML = `
				<strong>Camera Error:</strong> ${text}
				<hr>
				<small>
					Troubleshooting steps:
					<ol class="mb-0 ps-3">
						<li>Check if your camera is properly connected</li>
						<li>Make sure no other application is using the camera</li>
						<li>Allow camera permissions when prompted</li>
						<li>Try refreshing the page</li>
						<li>If using HTTP, switch to using localhost:5000 or HTTPS</li>
					</ol>
				</small>
			`;
			statusCard.appendChild(alert);
		}
	}

	function addRecognized(items){
		for(const item of items){
			const li = document.createElement('li');
			li.className = 'list-group-item d-flex justify-content-between align-items-center';
			
			const nameSpan = document.createElement('span');
			nameSpan.className = 'me-2';
			nameSpan.textContent = `${item.name} (${item.student_id})`;
			li.appendChild(nameSpan);

			const confidenceSpan = document.createElement('small');
			confidenceSpan.className = 'text-muted me-2';
			confidenceSpan.textContent = `${item.confidence}% match`;
			li.appendChild(confidenceSpan);

			const badge = document.createElement('span');
			if (item.already_checked_in) {
				badge.className = 'badge rounded-pill text-bg-warning';
				badge.textContent = `Already Checked In at ${item.check_in_time}`;
			} else {
				badge.className = `badge rounded-pill ${currentMode === 'check_in' ? 'text-bg-success' : 'text-bg-info'}`;
				badge.textContent = currentMode === 'check_in' ? 'Checked In' : 'Checked Out';
			}
			li.appendChild(badge);
			
			if (item.already_checked_in) {
				li.classList.add('text-muted', 'bg-light');
			}
			
			listEl.prepend(li);
		}
	}

	function isLocalhost(){
		const hostname = location.hostname;
		return hostname === 'localhost' || hostname === '127.0.0.1' || hostname === '[::1]';
	}

	function isSecureContext(){
		return location.protocol === 'https:' || isLocalhost();
	}

	async function startCamera(){
		try{
			console.log('[attendance] startCamera called');
			cameraReady = false;
			setStatus('⏳ Initializing camera...');
			
			// First check server-side camera availability
			try {
				const statusRes = await fetch('/api/camera-status');
				const statusJson = await statusRes.json();
				console.log('[attendance] Camera status response:', statusJson);
				if (!statusJson.ok || !statusJson.available || statusJson.available.length === 0) {
					throw new Error('No cameras detected on the server. Please check your camera connection.');
				}
				console.debug('[attendance] Server cameras available:', statusJson.available);
			} catch (err) {
				console.error('[attendance] Failed to check server camera status:', err);
			}

			if (isSecureContext()) {
				// For HTTPS/localhost, use direct camera access
				console.log('[attendance] Using secure context - requesting camera');
				setStatus('⏳ Requesting camera permissions...');
				ensureMediaDevices();
				
				// List available cameras
				const devices = await navigator.mediaDevices.enumerateDevices();
				const videoDevices = devices.filter(d => d.kind === 'videoinput');
				console.debug('[attendance] Available video devices:', videoDevices);
				
				if (videoDevices.length === 0) {
					throw new Error('No video devices found. Please check if your camera is connected.');
				}

				console.log('[attendance] Requesting getUserMedia...');
				stream = await navigator.mediaDevices.getUserMedia({ 
					video: {
						width: { ideal: 1280 },
						height: { ideal: 720 },
						facingMode: 'user'
					}, 
					audio: false 
				});
				
				console.log('[attendance] Got media stream:', stream);
				console.log('[attendance] Stream active:', stream.active);
				console.log('[attendance] Stream tracks:', stream.getTracks());
				setStatus('⏳ Starting video stream...');
				video.srcObject = stream;
				video.classList.remove('d-none'); // Ensure video is visible
				imgFallback.classList.add('d-none'); // Hide fallback
				console.log('[attendance] Video srcObject set');
				console.log('[attendance] Video element:', video);
				
				// Wait for metadata to be loaded
				await new Promise((resolve) => {
					if (video.readyState >= 2) {
						// Metadata already loaded
						resolve();
					} else {
						video.addEventListener('loadedmetadata', resolve, { once: true });
					}
				});
				
				console.log('[attendance] Video metadata loaded. Dimensions:', video.videoWidth, 'x', video.videoHeight);
				
				// Try to play
				try {
					await video.play();
					console.log('[attendance] Video.play() succeeded');
					console.log('[attendance] Video readyState:', video.readyState);
					console.log('[attendance] Video paused:', video.paused);
					console.log('[attendance] Video visibility check:');
					console.log('  - display:', window.getComputedStyle(video).display);
					console.log('  - opacity:', window.getComputedStyle(video).opacity);
					console.log('  - visibility:', window.getComputedStyle(video).visibility);
					console.log('  - width:', window.getComputedStyle(video).width);
					console.log('  - height:', window.getComputedStyle(video).height);
					console.log('  - z-index:', window.getComputedStyle(video).zIndex);
					
					// Force visibility
					video.style.display = 'block';
					video.style.opacity = '1';
					video.style.visibility = 'visible';
					
					// Force a status update
					cameraReady = true;
					debugState.cameraReady = true;
					updateDebugPanel();
					setStatus('✅ Camera started successfully');
					if(currentClass) startLoop();
				} catch (playErr) {
					console.error('[attendance] Video.play() failed:', playErr);
					setStatus('❌ Failed to play video: ' + playErr.message, true);
				}
			} else {
				// For HTTP, use server-side MJPEG server feed and show fallback <img>
				video.classList.add('d-none');
				imgFallback.classList.remove('d-none');
				imgFallback.src = '/video_feed';
				usingFallback = true;
				debugState.usingFallback = true;
				updateDebugPanel();
				// For MJPEG, 'load' fires for first frame; treat that as ready
				imgFallback.addEventListener('load', function _onImgLoad(){
					imgFallback.removeEventListener('load', _onImgLoad);
					cameraReady = true;
					debugState.cameraReady = true;
					updateDebugPanel();
					setStatus('Camera started (server stream)');
					if(currentClass) startLoop();
				});
			}
		}catch(err){
				console.error('[attendance] startCamera failed', err);
				let errorMessage = 'Failed to access camera: ' + err.message;
				
				// Provide more specific error messages based on the error
				if (err.name === 'NotAllowedError') {
					errorMessage = 'Camera access was denied. Please allow camera access in your browser settings.';
				} else if (err.name === 'NotFoundError') {
					errorMessage = 'No camera was found. Please check if your camera is properly connected.';
				} else if (err.name === 'NotReadableError') {
					errorMessage = 'Camera is in use by another application. Please close other apps using the camera.';
				} else if (!isSecureContext()) {
					errorMessage = 'Camera access requires a secure connection. Please use http://localhost:5000 or HTTPS.';
				}
				
				setStatus(errorMessage, true);
				startBtn.disabled = false;
				stopBtn.disabled = true;
			}
	}

	function stopCamera(){
		try{
			// Stop recognition loop
			stopLoop();
			// Stop local media tracks if present
			if(stream && stream.getTracks){
				stream.getTracks().forEach(t => { try{ t.stop(); }catch(e){} });
			}
			stream = null;
			// Reset video/img elements
			try{ video.srcObject = null; }catch(e){}
			if(usingFallback){
				imgFallback.src = '';
				imgFallback.classList.add('d-none');
				video.classList.remove('d-none');
			}
			cameraReady = false;
			usingFallback = false;
			debugState.cameraReady = false;
			debugState.usingFallback = false;
			debugState.timerRunning = false;
			updateDebugPanel();
			setStatus('Camera stopped');
		}catch(e){ console.debug('stopCamera error', e); }
	}

	function startLoop(){
		console.log('[attendance] startLoop called, currentClass:', currentClass);
		stopLoop();
		timerId = setInterval(captureAndRecognize, 1200);
		debugState.timerRunning = true;
		updateDebugPanel();
		console.log('[attendance] Loop started, timerId:', timerId);
	}
	function stopLoop(){ if(timerId){ clearInterval(timerId); timerId = null; } debugState.timerRunning = false; updateDebugPanel(); }

	function updateDebugPanel(){
		try{
			if(!debugPanel){
				const parent = statusEl.closest('.card-body') || document.body;
				debugPanel = document.createElement('div');
				debugPanel.className = 'mt-2 small text-muted';
				parent.appendChild(debugPanel);
			}
			debugPanel.innerHTML = `Debug: cameraReady=${debugState.cameraReady} usingFallback=${debugState.usingFallback} timerRunning=${!!timerId} session=${debugState.currentSession || 'none'}`;
		}catch(e){ console.debug('Failed to update debug panel', e); }
	}

	// Manual check-in/out with student number
	async function manualCheckInOut(studentNumber, mode) {
		try {
			setStatus(`Processing ${mode === 'check_in' ? 'check-in' : 'check-out'} for student ${studentNumber}...`);
			
			const response = await fetch('/api/manual-attendance', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					student_id: studentNumber,
					class_name: currentSession,
					mode: mode
				})
			});
			
			const data = await response.json();
			
			if (data.ok) {
				setStatus(`✅ ${data.message || 'Success'}`);
				if (mode === 'check_in') {
					addToPresent(studentNumber);
					addToList(studentNumber, data.student_name || 'Student', 'Checked In');
				} else {
					addToList(studentNumber, data.student_name || 'Student', 'Completed');
				}
				// Clear the input field
				const studentNumberInput = document.getElementById('student-number-input');
				if (studentNumberInput) {
					studentNumberInput.value = '';
				}
			} else {
				setStatus(`❌ ${data.error || 'Failed to process attendance'}`, true);
			}
		} catch (err) {
			setStatus(`❌ Error: ${err.message}`, true);
		}
	}

	const sessionSelect = document.getElementById('class-select');
	// currentSession variable declared at top

	// Check-in/check-out button handlers
	checkInBtn.addEventListener('click', async function() {
		if (!currentSession) {
			setStatus('⚠️ Please select a session first');
			return;
		}
		
		// Check if manual student number is entered
		const studentNumberInput = document.getElementById('student-number-input');
		const manualStudentNumber = studentNumberInput?.value.trim();
		
		if (manualStudentNumber) {
			// Manual check-in with student number
			await manualCheckInOut(manualStudentNumber, 'check_in');
			return;
		}
		
		// Check if the selected session is currently active
		try {
			const res = await fetch('/api/active-sessions');
			const json = await res.json();
			
			if (json.ok) {
				const isActive = json.active_sessions.some(s => s.class_name === currentSession);
				
				if (!isActive) {
					setStatus('⚠️ Cannot check in: This session is not currently active', true);
					alert(`Cannot check in: ${currentSession} is not currently active.\n\nStudents can only check in during active sessions (between start time and end time).`);
					return;
				}
			}
		} catch (err) {
			console.error('Failed to verify active session:', err);
			// Continue anyway - server will validate
		}
		
		// Otherwise use face recognition mode
		currentMode = 'check_in';
		checkInBtn.classList.add('btn-success');
		checkInBtn.classList.remove('btn-outline-success');
		checkOutBtn.classList.add('btn-outline-info');
		checkOutBtn.classList.remove('btn-info');
		setStatus('Mode: Check In - Recognizing faces...');
		// Restart recognition loop if camera is ready
		if (cameraReady) {
			startLoop();
		}
	});

	checkOutBtn.addEventListener('click', async function() {
		if (!currentSession) {
			setStatus('⚠️ Please select a session first');
			return;
		}
		
		// Check if manual student number is entered
		const studentNumberInput = document.getElementById('student-number-input');
		const manualStudentNumber = studentNumberInput?.value.trim();
		
		if (manualStudentNumber) {
			// Manual check-out with student number
			await manualCheckInOut(manualStudentNumber, 'check_out');
			return;
		}
		
		// Otherwise use face recognition mode
		currentMode = 'check_out';
		checkOutBtn.classList.add('btn-info');
		checkOutBtn.classList.remove('btn-outline-info');
		checkInBtn.classList.add('btn-outline-success');
		checkInBtn.classList.remove('btn-success');
		setStatus('Mode: Check Out - Recognizing faces...');
		// Restart recognition loop if camera is ready
		if (cameraReady) {
			startLoop();
		}
	});

	sessionSelect?.addEventListener('change', function(){
		const newSession = this.value;
		
		if (!newSession) {
			endSession();
			setStatus('Select an active session to start');
			return;
		}
		
		// Check if this session is actually active
		const isActive = activeSessions.some(s => s.class_name === newSession);
		if (!isActive) {
			alert('This session is not currently active. Please select an active session.');
			this.value = currentSession || '';
			return;
		}
		
		if (currentSession && newSession !== currentSession) {
			if (!confirm(`Switch from ${currentSession} to ${newSession}?`)) {
				this.value = currentSession;
				return;
			}
			endSession();
		}
		
		currentSession = newSession;
		debugState.currentSession = currentSession;
		updateDebugPanel();
		
		startSession(currentSession);
		setStatus(`Session selected: ${currentSession}`);
		
		// If camera is already ready, start recognition loop now
		if(cameraReady){
			startLoop();
		} else {
			setStatus(`Session selected: ${currentSession} (waiting for camera)`);
		}
	});

	// Start/Stop button handlers
	startBtn?.addEventListener('click', function(){
		if (!currentClass && !currentSession) {
			setStatus('⚠️ Please select an exam session first', true);
			alert('Please select an exam session from the dropdown before starting the camera.');
			return;
		}
		setStatus('Starting camera...');
		startBtn.disabled = true;
		stopBtn.disabled = false;
		startCamera();
	});

	stopBtn?.addEventListener('click', function(){
		stopBtn.disabled = true;
		startBtn.disabled = false;
		stopCamera();
	});



	async function captureAndRecognize(){
		console.log('[attendance] captureAndRecognize called');
		// Choose source element depending on whether we're using direct video or image fallback
		const srcEl = usingFallback ? imgFallback : video;
		// Ensure the source has dimensions ready
		const width = srcEl.videoWidth || srcEl.naturalWidth || srcEl.width;
		const height = srcEl.videoHeight || srcEl.naturalHeight || srcEl.height;
		console.log('[attendance] Source dimensions:', width, 'x', height);
		if(!width || !height) {
			console.log('[attendance] No dimensions, skipping');
			return;
		}
		if(!currentClass){
			console.log('[attendance] No class selected');
			setStatus('Please select a class first');
			return;
		}
		canvas.width = width;
		canvas.height = height;
		const ctx = canvas.getContext('2d');
		ctx.drawImage(srcEl, 0, 0, width, height);
		const dataUrl = canvas.toDataURL('image/jpeg', 0.8);
		setStatus('Recognizing...');
		try{
			const res = await fetch('/api/recognize', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ 
				image: dataUrl, 
				class_name: currentClass,
				mode: currentMode 
			})
			});
			const json = await res.json();
			if(json.ok){
				// Draw overlays if face boxes are provided
				if(Array.isArray(json.faces) && overlay){
					drawOverlays(json.faces, width, height);
				}
				if(json.recognized && json.recognized.length > 0){
					// Split recognized students into new and already checked in
					const newStudents = json.recognized.filter(r => !r.already_checked_in);
					const alreadyCheckedIn = json.recognized.filter(r => r.already_checked_in);
					
					let statusMessage = [];
					let shouldStopLoop = false;
					
					if(newStudents.length > 0) {
						const newNames = newStudents.map(r => `${r.name} (${r.confidence}% confidence)`).join(', ');
						if(json.logged && json.logged.length){
							const newly = newStudents.filter(r => json.logged.includes(r.student_id));
							addRecognized(newly);
							// Add newly checked-in students to present count
							newly.forEach(student => addToPresent(student.student_id));
							statusMessage.push(`✅ Successfully ${currentMode === 'check_in' ? 'checked in' : 'checked out'}: ${newNames}`);
							shouldStopLoop = true; // Stop loop after successful check-in/out
						}
						if(json.updated && json.updated.length){
							statusMessage.push(`✅ Updated attendance for: ${newNames}`);
							shouldStopLoop = true; // Stop loop after update
						}
					}
					
					if(alreadyCheckedIn.length > 0) {
						const checkedInNames = alreadyCheckedIn.map(r => `${r.name} (at ${r.check_in_time})`).join(', ');
						statusMessage.push(`ℹ️ Already checked in: ${checkedInNames}`);
						addRecognized(alreadyCheckedIn);
						shouldStopLoop = true; // Also stop loop when student is already checked in
					}
					
					setStatus(statusMessage.join('\n'));
					
					// Stop recognition loop after successful check-in/out or already checked in
					if(shouldStopLoop) {
						stopLoop();
						console.log('[attendance] Stopping loop - attendance logged or already present');
					}
				}else if(json.faces && json.faces.length > 0){
					setStatus('⚠️ Face detected but not recognized - please register first');
				}else{
					setStatus('⚠️ No faces detected - please ensure you are visible in the camera');
				}
			}else{
				setStatus(json.error || 'Error');
			}
		}catch(err){
			setStatus('Request failed: ' + err.message);
		}
	}

	function drawOverlays(faces, width, height){
		if(!overlay) return;
		overlay.width = width;
		overlay.height = height;
		const ctx = overlay.getContext('2d');
		ctx.clearRect(0,0,overlay.width, overlay.height);
		ctx.lineWidth = Math.max(2, Math.round(Math.min(width, height) / 200));
		ctx.font = `${Math.max(12, Math.round(Math.min(width, height) / 40))}px Arial`;
		
		for(const f of faces){
			const box = f.box; // [left, top, right, bottom]
			const left = box[0];
			const top = box[1];
			const right = box[2];
			const bottom = box[3];
			const w = right - left;
			const h = bottom - top;
			
			// Set colors based on recognition and attendance status
			if (f.matched) {
				if (f.matched.already_checked_in) {
					ctx.strokeStyle = '#ffa500'; // Orange for already checked in
				} else {
					ctx.strokeStyle = f.matched.confidence >= 80 ? '#00ff00' : '#ffff00'; // Green for high confidence, yellow for lower
				}
			} else {
				ctx.strokeStyle = '#ff0000'; // Red for unrecognized faces
			}
			
			ctx.strokeRect(left, top, w, h);
			
			// Draw label background
			let label;
			if (f.matched) {
				if (f.matched.already_checked_in) {
					label = `${f.matched.name} (Already Checked In)`;
				} else {
					label = `${f.matched.name} (${f.matched.confidence}%)`;
				}
			} else {
				label = 'Unknown - Please Register';
			}
			
			const textW = ctx.measureText(label).width + 6;
			ctx.fillStyle = ctx.strokeStyle;
			ctx.fillRect(left, Math.max(0, top - 22), textW, 22);
			
			// Draw label text
			ctx.fillStyle = 'black';
			ctx.fillText(label, left + 3, Math.max(14, top - 6));
			
			// Draw confidence indicator if matched
			if (f.matched) {
				const barWidth = 40;
				const barHeight = 4;
				const barY = bottom + 4;
				// Background bar
				ctx.fillStyle = '#333333';
				ctx.fillRect(left, barY, barWidth, barHeight);
				// Confidence bar
				ctx.fillStyle = ctx.strokeStyle;
				ctx.fillRect(left, barY, barWidth * (f.matched.confidence / 100), barHeight);
			}
		}
	}

	// Load active sessions when page loads
	loadActiveSessions();
	
	// Refresh active sessions every 30 seconds
	activeSessionsTimer = setInterval(loadActiveSessions, 30000);

	// Do not auto-start camera; wait for user to click Start Camera
	startBtn && (startBtn.disabled = false);
	stopBtn && (stopBtn.disabled = true);
})();
