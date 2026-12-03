import assert from 'node:assert/strict';
import { test } from 'node:test';

const syntheticChange = process.env.SYNTHETIC_JUNIT_AFTER === '1';
test('looks up a product', () => assert.equal(3 * 2, 6));
if (!syntheticChange) test('applies a coupon', () => assert.equal(20 - 2, 18));
test('confirms an order', {skip: syntheticChange}, () => assert.equal('ready'.toUpperCase(), 'READY'));
if (syntheticChange) test('previews a receipt', () => assert.equal(3 + 5, 8));
