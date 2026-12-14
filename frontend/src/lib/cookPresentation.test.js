import test from 'node:test';
import assert from 'node:assert/strict';
import { ingredientState, purchaseState } from './cookPresentation.js';

const ingredient = { total_needed:'600',stock_covered:'0',meal_coverage:'0',orders_covered:'0',needs_check:false };
test('ingredient readiness distinguishes unknown, empty, partial and meal coverage', () => {
  assert.equal(ingredientState({...ingredient,needs_check:true}), 'Needs checking');
  assert.equal(ingredientState(ingredient), 'Missing');
  assert.equal(ingredientState({...ingredient,stock_covered:'250'}), 'Partial');
  assert.equal(ingredientState({...ingredient,meal_coverage:'600',needs_check:true}), 'Available');
  assert.equal(ingredientState({...ingredient,orders_covered:'600'}), 'Missing');
  assert.equal(ingredientState({...ingredient,stock_covered:'600',needs_recheck:true}), 'Needs recheck');
  assert.equal(ingredientState({...ingredient,unit_review:true}), 'Review units');
});
test('purchase labels distinguish approval, external purchase and complete receipts', () => {
  const purchase = {id:7,approval_required:[]};
  assert.equal(purchaseState(purchase,[]),'Approved to record');
  assert.equal(purchaseState({...purchase,approval_required:['Owner approval']},[]),'Pending approval');
  const recorded = {...purchase,committed_at:'2026-12-12'};
  assert.equal(purchaseState(recorded,[]),'Purchased');
  const receipt = {purchase_id:7,outstanding_quantity:'0',received_quantity:'10',cancelled_quantity:'0'};
  assert.equal(purchaseState(recorded,[receipt]),'Received');
  assert.equal(purchaseState(recorded,[{...receipt,outstanding_quantity:'5'}]),'Purchased');
  assert.equal(purchaseState(recorded,[{...receipt,cancelled_quantity:'5'}]),'Purchased');
});
