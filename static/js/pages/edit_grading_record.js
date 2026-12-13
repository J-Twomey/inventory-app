import { confirmResubGradeRemoval } from '../helpers/resub_confirm.js';

document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('edit-grading-record-form');
  if (!form || form.dataset.protectsResubGrade !== 'true') return;

  const crackedBox = form.elements.is_cracked;
  const wasCracked = crackedBox.checked;

  form.addEventListener('submit', (event) => {
    if (wasCracked || !crackedBox.checked) return;
    if (!confirmResubGradeRemoval(form, 'Setting this grading record as cracked')) {
      event.preventDefault();
    }
  });
});
