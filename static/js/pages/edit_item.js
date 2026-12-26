import {
  getOriginalFormValues,
  disableUnchangedFields,
  clearInvalidMarksOnUserChange,
} from '../helpers/form_utils.js';
import { confirmResubGradeRemoval } from '../helpers/resub_confirm.js';

// Mirrors item_update_removes_purchase_grade in crud.py
function removesResubPurchaseGrade(form, originalValues) {
  if (form.dataset.itemIntent !== 'RESUB' || form.dataset.hasSubmissions === 'true') return false;
  if (form.elements.intent.value !== 'RESUB') return false;

  const clearsGrade =
    originalValues.purchase_grade !== '' && form.elements.purchase_grade.value === '';
  const setsCracked =
    !originalValues.cracked_from_purchase && form.elements.cracked_from_purchase.checked;
  return clearsGrade || setsCracked;
}

document.addEventListener('DOMContentLoaded', () => {
  const errorDialog = document.getElementById('edit-error-dialog');
  if (errorDialog) errorDialog.showModal();

  const form = document.querySelector('form');
  if (!form) return;

  clearInvalidMarksOnUserChange(form);

  const originalTemplate = document.getElementById('original-form-values');
  const originalValues = getOriginalFormValues(originalTemplate ? originalTemplate.content : form);

  form.addEventListener('submit', (event) => {
    if (
      removesResubPurchaseGrade(form, originalValues) &&
      !confirmResubGradeRemoval(form, 'Removing the purchase grade')
    ) {
      event.preventDefault();
      return;
    }
    disableUnchangedFields(form, originalValues);
  });
});
