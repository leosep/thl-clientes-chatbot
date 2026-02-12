let sender = 'web_user';

// Security: Generate random sender for web users
if (sender === 'web_user') {
    sender = 'web_' + Math.random().toString(36).substring(2, 15);
}

// Focus the message input on load
document.getElementById('message').focus();

document.getElementById('send').addEventListener('click', () => {
    const message = document.getElementById('message').value.trim();
    if (message) {
        sendMessage(message);
        document.getElementById('message').value = '';
    }
});

document.getElementById('message').addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        document.getElementById('send').click();
    }
});

// Security: Validate and sanitize message before sending
function sanitizeMessage(text) {
    // Remove any HTML/script tags
    let sanitized = text.replace(/<[^>]*>/g, '');
    // Remove control characters
    sanitized = sanitized.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/g, '');
    // Limit length
    return sanitized.substring(0, 4096);
}

function sendMessage(text) {
    // Security: Sanitize input
    const sanitizedText = sanitizeMessage(text);
    if (!sanitizedText || sanitizedText.length === 0) {
        displayMessage('Por favor, ingresa un mensaje valido.', 'bot');
        return;
    }
    
    displayMessage(sanitizedText, 'user');
    
    fetch('/ask', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            question: sanitizedText,
            sender: sender
        })
    })
    .then(response => {
        if (!response.ok) {
            throw new Error('HTTP error! status: ' + response.status);
        }
        return response.json();
    })
    .then(data => {
        displayMessage(data.answer, 'bot');
    })
    .catch(error => {
        console.error('Error:', error);
        displayMessage('Disculpa, hubo un error al procesar tu mensaje. Por favor, intentalo de nuevo.', 'bot');
    });
}

function displayMessage(text, type) {
    const messagesDiv = document.getElementById('chat-messages');
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message ' + type;

    const bubbleDiv = document.createElement('div');
    bubbleDiv.className = 'message-bubble';
    
    // Security: Escape HTML before displaying to prevent XSS
    // First, configure marked to handle headers as plain text
    marked.setOptions({
        headerIds: false,
        mangle: false
    });
    
    // Parse markdown using marked
    let parsedText = marked.parse(text);
    
    // Security: Additional HTML escaping to prevent XSS
    const escapeHtml = function(unsafe) {
        if (typeof unsafe !== 'string') return '';
        return unsafe
            .replace(/&/g, '&')
            .replace(/</g, '<')
            .replace(/>/g, '>')
            .replace(/"/g, '"')
            .replace(/'/g, '&#039;');
    };
    
    // Security: Escape the entire parsed content
    const safeHtml = escapeHtml(parsedText);
    bubbleDiv.innerHTML = safeHtml;

    messageDiv.appendChild(bubbleDiv);
    messagesDiv.appendChild(messageDiv);

    // Scroll to bottom
    messagesDiv.scrollTop = messagesDiv.scrollHeight;
}
