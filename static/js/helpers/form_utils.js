const trackedInputTypes = ['text', 'number', 'hidden', 'date'];

// root is a form, or any element or fragment holding the same named inputs
export function getOriginalFormValues(root) {
  const values = {};
  for (const input of root.querySelectorAll('input[name], select[name]')) {
    if (
      trackedInputTypes.includes(input.type) ||
      input.tagName.toLowerCase() === 'select'
    ) {
      values[input.name] = input.value;
    } else if (input.type === 'checkbox') {
      values[input.name] = input.checked;
    }
  }
  return values;
}

// Checkboxes are always submitted, as an absent one is indistinguishable from an unchecked one
export function disableUnchangedFields(form, originalValues) {
  for (const input of form.elements) {
    const name = input.name;
    if (!name) continue;

    if (
      trackedInputTypes.includes(input.type) ||
      input.tagName.toLowerCase() === 'select'
    ) {
      if (input.value === originalValues[name]) {
        input.disabled = true;
      }
    }
  }
}

// Only a change made by the user clears the outline: scripts such as browser extensions can fire
// change events on page load, which would otherwise clear it before it is seen
export function clearInvalidMarksOnUserChange(form) {
  for (const input of form.querySelectorAll('[aria-invalid="true"]')) {
    const clear = (event) => {
      if (!event.isTrusted) return;
      input.removeAttribute('aria-invalid');
      input.removeEventListener('change', clear);
    };
    input.addEventListener('change', clear);
  }
}
