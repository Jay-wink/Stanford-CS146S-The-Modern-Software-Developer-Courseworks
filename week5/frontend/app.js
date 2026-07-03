async function fetchJSON(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let message = await res.text();
    try {
      const body = JSON.parse(message);
      if (body.detail) {
        message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      }
    } catch (_) {
      // Keep the raw response text when the server does not return JSON.
    }
    throw new Error(message || `Request failed with ${res.status}`);
  }
  if (res.status === 204) return null;
  return res.json();
}

let notes = [];
let editingNoteId = null;
let nextTempNoteId = -1;

function setNotesError(message) {
  const error = document.getElementById('notes-error');
  error.textContent = message || '';
}

function cloneNotes(items) {
  return items.map((note) => ({ ...note }));
}

function renderNotes() {
  const list = document.getElementById('notes');
  list.innerHTML = '';

  for (const note of notes) {
    const li = document.createElement('li');
    li.className = 'note-item';

    if (editingNoteId === note.id) {
      const form = document.createElement('form');
      form.className = 'note-edit-form';

      const titleInput = document.createElement('input');
      titleInput.value = note.title;
      titleInput.required = true;
      titleInput.maxLength = 200;
      titleInput.setAttribute('aria-label', 'Note title');

      const contentInput = document.createElement('input');
      contentInput.value = note.content;
      contentInput.required = true;
      contentInput.maxLength = 10000;
      contentInput.setAttribute('aria-label', 'Note content');

      const saveButton = document.createElement('button');
      saveButton.type = 'submit';
      saveButton.textContent = 'Save';

      const cancelButton = document.createElement('button');
      cancelButton.type = 'button';
      cancelButton.textContent = 'Cancel';
      cancelButton.onclick = () => {
        editingNoteId = null;
        setNotesError('');
        renderNotes();
      };

      form.appendChild(titleInput);
      form.appendChild(contentInput);
      form.appendChild(saveButton);
      form.appendChild(cancelButton);
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        await updateNote(note.id, titleInput.value, contentInput.value);
      });

      li.appendChild(form);
    } else {
      const text = document.createElement('span');
      text.className = 'note-text';
      text.textContent = `${note.title}: ${note.content}`;

      const controls = document.createElement('span');
      controls.className = 'note-controls';

      const editButton = document.createElement('button');
      editButton.type = 'button';
      editButton.textContent = 'Edit';
      editButton.disabled = note.pending;
      editButton.onclick = () => {
        editingNoteId = note.id;
        setNotesError('');
        renderNotes();
      };

      const deleteButton = document.createElement('button');
      deleteButton.type = 'button';
      deleteButton.textContent = 'Delete';
      deleteButton.disabled = note.pending;
      deleteButton.onclick = () => deleteNote(note.id);

      controls.appendChild(editButton);
      controls.appendChild(deleteButton);
      li.appendChild(text);
      if (note.pending) {
        const pending = document.createElement('span');
        pending.className = 'pending';
        pending.textContent = 'Saving...';
        li.appendChild(pending);
      }
      li.appendChild(controls);
    }

    list.appendChild(li);
  }
}

async function loadNotes() {
  try {
    notes = await fetchJSON('/notes/');
    editingNoteId = null;
    setNotesError('');
    renderNotes();
  } catch (error) {
    setNotesError(`Could not load notes: ${error.message}`);
  }
}

async function updateNote(id, title, content) {
  const nextTitle = title.trim();
  const nextContent = content.trim();
  if (!nextTitle || !nextContent) {
    setNotesError('Title and content are required.');
    return;
  }

  const previousNotes = cloneNotes(notes);
  const previousEditingNoteId = editingNoteId;
  notes = notes.map((note) =>
    note.id === id ? { ...note, title: nextTitle, content: nextContent } : note,
  );
  editingNoteId = null;
  setNotesError('');
  renderNotes();

  try {
    const savedNote = await fetchJSON(`/notes/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: nextTitle, content: nextContent }),
    });
    notes = notes.map((note) => (note.id === id ? savedNote : note));
    renderNotes();
  } catch (error) {
    notes = previousNotes;
    editingNoteId = previousEditingNoteId;
    setNotesError(`Could not update note: ${error.message}`);
    renderNotes();
  }
}

async function deleteNote(id) {
  const previousNotes = cloneNotes(notes);
  const previousEditingNoteId = editingNoteId;
  notes = notes.filter((note) => note.id !== id);
  editingNoteId = editingNoteId === id ? null : editingNoteId;
  setNotesError('');
  renderNotes();

  try {
    await fetchJSON(`/notes/${id}`, { method: 'DELETE' });
  } catch (error) {
    notes = previousNotes;
    editingNoteId = previousEditingNoteId;
    setNotesError(`Could not delete note: ${error.message}`);
    renderNotes();
  }
}

async function loadActions() {
  const list = document.getElementById('actions');
  list.innerHTML = '';
  const items = await fetchJSON('/action-items/');
  for (const a of items) {
    const li = document.createElement('li');
    li.textContent = `${a.description} [${a.completed ? 'done' : 'open'}]`;
    if (!a.completed) {
      const btn = document.createElement('button');
      btn.textContent = 'Complete';
      btn.onclick = async () => {
        await fetchJSON(`/action-items/${a.id}/complete`, { method: 'PUT' });
        loadActions();
      };
      li.appendChild(btn);
    }
    list.appendChild(li);
  }
}

window.addEventListener('DOMContentLoaded', () => {
  document.getElementById('note-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const titleInput = document.getElementById('note-title');
    const contentInput = document.getElementById('note-content');
    const title = titleInput.value.trim();
    const content = contentInput.value.trim();
    if (!title || !content) {
      setNotesError('Title and content are required.');
      return;
    }

    const previousNotes = cloneNotes(notes);
    const tempId = nextTempNoteId;
    nextTempNoteId -= 1;
    notes = [...notes, { id: tempId, title, content, pending: true }];
    setNotesError('');
    renderNotes();
    e.target.reset();

    try {
      const savedNote = await fetchJSON('/notes/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, content }),
      });
      notes = notes.map((note) => (note.id === tempId ? savedNote : note));
      renderNotes();
    } catch (error) {
      notes = previousNotes;
      titleInput.value = title;
      contentInput.value = content;
      setNotesError(`Could not create note: ${error.message}`);
      renderNotes();
    }
  });

  document.getElementById('action-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const description = document.getElementById('action-desc').value;
    await fetchJSON('/action-items/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ description }),
    });
    e.target.reset();
    loadActions();
  });

  loadNotes();
  loadActions();
});
