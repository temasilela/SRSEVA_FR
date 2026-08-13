(function(){
	const video = document.getElementById('video');
	const canvas = document.getElementById('canvas');
	const startBtn = document.getElementById('start');
	const captureBtn = document.getElementById('capture');
	const nameInput = document.getElementById('name');
	const idInput = document.getElementById('student_id');
	const emailPrefixInput = document.getElementById('email_prefix');
	const emailInput = document.getElementById('email');
	const message = document.getElementById('message');
	const progressBar = document.getElementById('capture-progress');
	const progressBarInner = progressBar.querySelector('.progress-bar');
	const previewContainer = document.getElementById('preview-container');

	// Construct full email when prefix changes
	if (emailPrefixInput) {
		emailPrefixInput.addEventListener('input', function() {
			// Remove non-digit characters
			let value = this.value.replace(/\D/g, '');
			// Limit to 9 digits
			if (value.length > 9) {
				value = value.substring(0, 9);
			}
			this.value = value;
			emailInput.value = value ? value + '@tut4life.ac.za' : '';
		});
	}

	let stream;
	const REQUIRED_IMAGES = 5;  // Reduced from 10 to 5 for faster uploads
	const CAPTURE_INTERVAL = 500; // 0.5 seconds between captures
	let capturedImages = [];
	let isCapturing = false;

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

	function showMessage(text, type){
		message.textContent = text;
		message.className = `alert alert-${type}`;
		message.classList.remove('d-none');
	}

	function updateProgress() {
		const progress = (capturedImages.length / REQUIRED_IMAGES) * 100;
		progressBarInner.style.width = `${progress}%`;
		progressBarInner.setAttribute('aria-valuenow', progress);
		progressBarInner.textContent = `${capturedImages.length}/${REQUIRED_IMAGES} Images`;
	}

	function addImagePreview(imageDataUrl) {
		const col = document.createElement('div');
		col.className = 'col-md-2 col-4';
		
		const img = document.createElement('img');
		img.src = imageDataUrl;
		img.className = 'img-thumbnail w-100';
		img.style.aspectRatio = '1';
		img.style.objectFit = 'cover';
		
		col.appendChild(img);
		previewContainer.appendChild(col);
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
			ensureMediaDevices();
			// Try to access camera - browsers allow it on localhost/127.0.0.1 with HTTP, or any HTTPS URL
			stream = await navigator.mediaDevices.getUserMedia({ 
				video: { 
					width: { ideal: 1280 },
					height: { ideal: 720 },
					facingMode: 'user'
				}
			});
			video.srcObject = stream;
			await video.play();
			captureBtn.disabled = false;
			startBtn.textContent = 'Restart Camera';
			showMessage('Camera started. You can now start capturing images.', 'info');
		} catch(err) {
			let errorMsg = 'Failed to access camera: ' + err.message;
			if (!isSecureContext()) {
				errorMsg += ' Please access this page via http://localhost:5000, http://127.0.0.1:5000, or https://your-ip:5000 (after enabling HTTPS).';
			}
			showMessage(errorMsg, 'danger');
			document.getElementById('browser-warning').classList.remove('d-none');
		}
	}

	function stopCamera() {
		if(stream) {
			stream.getTracks().forEach(track => track.stop());
			video.srcObject = null;
			captureBtn.disabled = true;
		}
	}

	async function captureImage() {
		if(!video.videoWidth){
			showMessage('Camera not ready yet', 'warning');
			return false;
		}

		// Resize to smaller dimensions to reduce payload size
		const maxWidth = 640;
		const maxHeight = 480;
		let width = video.videoWidth;
		let height = video.videoHeight;
		
		if (width > maxWidth) {
			height = (height * maxWidth) / width;
			width = maxWidth;
		}
		if (height > maxHeight) {
			width = (width * maxHeight) / height;
			height = maxHeight;
		}
		
		canvas.width = width;
		canvas.height = height;
		const context = canvas.getContext('2d');
		context.drawImage(video, 0, 0, width, height);
		
		// Lower quality to reduce size (0.6 instead of 0.8)
		const imageDataUrl = canvas.toDataURL('image/jpeg', 0.6);
		
		try {
			// Check if face is detectable in the image
			const response = await fetch('/api/validate-face', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ image: imageDataUrl })
			});
			
			const data = await response.json();
			if (data.ok && data.faces_detected === 1) {
				capturedImages.push(imageDataUrl);
				addImagePreview(imageDataUrl);
				updateProgress();
				return true;
			} else {
				showMessage(data.error || 'No face detected, please look at the camera', 'warning');
				return false;
			}
		} catch(err) {
			showMessage('Error validating image: ' + err.message, 'danger');
			return false;
		}
	}

	async function registerStudent() {
		// Collect selected sessions with their marks and time slots
		const sessionCheckboxes = document.querySelectorAll('.session-checkbox:checked');
		const sessionsWithMarks = [];
		let hasInvalidMarks = false;
		
		// Validate each selected session has a mark >= 40
		sessionCheckboxes.forEach((checkbox, idx) => {
			const sessionName = checkbox.value;
			const sessionIndex = checkbox.id.replace('session-', '');
			const markInput = document.getElementById('mark-' + sessionIndex);
			const mark = parseInt(markInput.value);
			
			// Validate mark
			if (!markInput.value || isNaN(mark)) {
				markInput.classList.add('is-invalid');
				hasInvalidMarks = true;
			} else if (mark < 40) {
				markInput.classList.add('is-invalid');
				const errorId = 'mark-error-' + sessionIndex;
				const errorEl = document.getElementById(errorId);
				if (errorEl) errorEl.style.display = 'block';
				hasInvalidMarks = true;
			} else {
				markInput.classList.remove('is-invalid');
				const errorId = 'mark-error-' + sessionIndex;
				const errorEl = document.getElementById(errorId);
				if (errorEl) errorEl.style.display = 'none';
				// Add to array if valid
				sessionsWithMarks.push({ session: sessionName, mark: mark });
			}
		});
		
		if(!nameInput.value || !idInput.value || !emailPrefixInput.value || sessionCheckboxes.length === 0){
			showMessage('Please fill in all required fields and select at least one session', 'warning');
			if (sessionCheckboxes.length === 0) {
				document.getElementById('sessions-error').style.display = 'block';
			}
			if (!emailPrefixInput.value) {
				emailPrefixInput.classList.add('is-invalid');
			}
			return;
		}
		
		if (hasInvalidMarks) {
			showMessage('⚠️ Please enter valid predicate marks (40 or above) for all selected sessions.', 'danger');
			return;
		}
		
		document.getElementById('sessions-error').style.display = 'none';
		emailPrefixInput.classList.remove('is-invalid');

		// Validate email prefix (must be exactly 9 digits, not starting with 0)
		const emailPrefix = emailPrefixInput.value.trim();
		const emailPrefixRegex = /^[1-9][0-9]{8}$/;
		if (!emailPrefixRegex.test(emailPrefix)) {
			showMessage('Student email must be exactly 9 digits and cannot start with 0', 'warning');
			emailPrefixInput.classList.add('is-invalid');
			return;
		}
		emailPrefixInput.classList.remove('is-invalid');

		// Validate email format (should be constructed already)
		const emailRegex = /^[1-9][0-9]{8}@tut4life\.ac\.za$/;
		if (!emailRegex.test(emailInput.value)) {
			showMessage('Please enter a valid 9-digit student number for your email', 'warning');
			emailPrefixInput.classList.add('is-invalid');
			return;
		}
		emailPrefixInput.classList.remove('is-invalid');

		isCapturing = false;
		captureBtn.disabled = true;
		showMessage('Processing registration... This may take a moment.', 'info');

		const payload = {
			name: nameInput.value,
			student_id: idInput.value,
			email: emailInput.value,
			sessions_with_marks: sessionsWithMarks,  // Array of {session, mark}
			images: capturedImages
		};
		
		showMessage('Uploading images and registering student... Please wait.', 'secondary');
		
		try{
			// Add timeout to fetch (60 seconds)
			const controller = new AbortController();
			const timeoutId = setTimeout(() => controller.abort(), 60000);
			
			const res = await fetch('/api/register', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(payload),
				signal: controller.signal
			});
			
			clearTimeout(timeoutId);
			
			const json = await res.json();
			
			if (!res.ok) {
				// Server returned an error - show the error message from the response
				showMessage(json.error || `Server error: ${res.status} ${res.statusText}`, 'danger');
				captureBtn.disabled = false;
				return;
			}
			
			if(json.ok){
				showMessage(`✅ ${json.message || 'Student registered successfully! Confirmation email sent.'}`, 'success');
				// Clear form and reset
				nameInput.value = '';
				idInput.value = '';
				emailPrefixInput.value = '';
				emailInput.value = '';
				// Uncheck all session checkboxes and clear their inputs
				document.querySelectorAll('.session-checkbox').forEach(cb => {
					cb.checked = false;
					const index = cb.id.replace('session-', '');
					const markInput = document.getElementById('mark-' + index);
					if (markInput) {
						markInput.value = '';
						markInput.disabled = true;
					}
				});
				capturedImages = [];
				previewContainer.innerHTML = '';
				updateProgress();
				stopCamera();
				captureBtn.disabled = true;
			}else{
				showMessage(json.error || 'Registration failed', 'danger');
				captureBtn.disabled = false;
			}
		}catch(err){
			if (err.name === 'AbortError') {
				showMessage('Request timed out. The images may be too large. Try again with better lighting.', 'danger');
			} else {
				showMessage('Request failed: ' + err.message + '. Please check your connection and try again.', 'danger');
			}
			captureBtn.disabled = false;
		}
	}

	async function captureAndRegister() {
		// Collect selected sessions with marks
		const sessionCheckboxes = document.querySelectorAll('.session-checkbox:checked');
		const sessionsWithMarks = [];
		let hasInvalidMarks = false;
		
		// Validate each selected session has a mark >= 40
		sessionCheckboxes.forEach((checkbox) => {
			const sessionName = checkbox.value;
			const sessionIndex = checkbox.id.replace('session-', '');
			const markInput = document.getElementById('mark-' + sessionIndex);
			const mark = parseInt(markInput.value);
			
			if (!markInput.value || isNaN(mark)) {
				markInput.classList.add('is-invalid');
				hasInvalidMarks = true;
				return;
			}
			
			if (mark < 40) {
				markInput.classList.add('is-invalid');
				hasInvalidMarks = true;
			} else {
				markInput.classList.remove('is-invalid');
				sessionsWithMarks.push({ session: sessionName, mark: mark });
			}
		});
		
		if(!nameInput.value || !idInput.value || !emailPrefixInput.value || sessionCheckboxes.length === 0){
			showMessage('Please fill in all required fields and select at least one session before capturing', 'warning');
			if (sessionCheckboxes.length === 0) {
				document.getElementById('sessions-error').style.display = 'block';
			}
			if (!emailPrefixInput.value) {
				emailPrefixInput.classList.add('is-invalid');
			}
			return;
		}
		
		if (hasInvalidMarks) {
			showMessage('⚠️ Please enter valid predicate marks (40 or above) for all selected sessions.', 'danger');
			return;
		}
		
		document.getElementById('sessions-error').style.display = 'none';
		emailPrefixInput.classList.remove('is-invalid');

		// Validate email prefix (must be exactly 9 digits, not starting with 0)
		const emailPrefix = emailPrefixInput.value.trim();
		const emailPrefixRegex = /^[1-9][0-9]{8}$/;
		if (!emailPrefixRegex.test(emailPrefix)) {
			showMessage('Student email must be exactly 9 digits and cannot start with 0', 'warning');
			emailPrefixInput.classList.add('is-invalid');
			return;
		}
		emailPrefixInput.classList.remove('is-invalid');

		// Validate email format (should be constructed already)
		const emailRegex = /^[1-9][0-9]{8}@tut4life\.ac\.za$/;
		if (!emailRegex.test(emailInput.value)) {
			showMessage('Please enter a valid 9-digit student number for your email', 'warning');
			emailPrefixInput.classList.add('is-invalid');
			return;
		}
		emailPrefixInput.classList.remove('is-invalid');

		if(isCapturing) return;
		
		isCapturing = true;
		captureBtn.disabled = true;
		capturedImages = [];
		previewContainer.innerHTML = '';
		updateProgress();
		
		showMessage('Capturing images... Please look at the camera and move your head slightly.', 'info');
		
		let successfulCaptures = 0;
		let attempts = 0;
		const maxAttempts = 30; // Try up to 30 times to get 10 good images
		
		while(successfulCaptures < REQUIRED_IMAGES && attempts < maxAttempts) {
			attempts++;
			const success = await captureImage();
			if(success) {
				successfulCaptures++;
				showMessage(`Captured ${successfulCaptures}/${REQUIRED_IMAGES} images...`, 'info');
			}
			await new Promise(resolve => setTimeout(resolve, CAPTURE_INTERVAL));
		}
		
		isCapturing = false;
		
		if(successfulCaptures >= REQUIRED_IMAGES) {
			showMessage('All images captured! Registering student...', 'success');
			await registerStudent();
		} else {
			showMessage(`Only captured ${successfulCaptures} valid images. Please try again.`, 'warning');
			captureBtn.disabled = false;
		}
	}

	startBtn?.addEventListener('click', startCamera);
	captureBtn?.addEventListener('click', captureAndRegister);
})();
