const { randomUUID } = require('crypto');

// Export handler for Netlify Functions
exports.handler = async (event, context) => {
  // Only allow POST requests
  if (event.httpMethod !== 'POST') {
    return {
      statusCode: 405,
      body: JSON.stringify({ ok: false, error: 'Method not allowed' })
    };
  }

  try {
    const body = JSON.parse(event.body || '{}');
    const email = (body.email || '').toString().trim().toLowerCase();
    const ref = (body.ref || 'unknown').toString().trim();
    const source = (body.source || 'lead-magnet').toString().trim();

    // Basic email validation
    const emailRegex = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
    if (!emailRegex.test(email)) {
      return {
        statusCode: 400,
        body: JSON.stringify({ ok: false, error: 'Please enter a valid email address.' })
      };
    }

    // Create subscriber record
    const record = {
      id: randomUUID().slice(0, 12),
      email: email,
      ref: ref,
      source: source,
      status: 'new',
      at: new Date().toISOString()
    };

    // Note: In production, this would save to a database or file storage
    // For Netlify free tier, you'll need an external database (e.g., Airtable, Supabase)
    // For now, we just return success

    return {
      statusCode: 200,
      body: JSON.stringify({
        ok: true,
        id: record.id,
        download: '/guide'
      })
    };
  } catch (error) {
    return {
      statusCode: 400,
      body: JSON.stringify({ ok: false, error: 'Bad request body.' })
    };
  }
};