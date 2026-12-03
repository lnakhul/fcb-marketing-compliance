import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { ApiError, workflowApi } from '../api/client';
import { NewSubmissionForm } from './NewSubmissionForm';

afterEach(() => vi.restoreAllMocks());

test('validates input and accepts a Markdown upload', async () => {
  const create = vi.spyOn(workflowApi, 'create');
  render(<NewSubmissionForm role="marketing" onOpen={() => {}} onCancel={() => {}} />);
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: '   ' } });
  fireEvent.change(screen.getByLabelText('Advertisement content'), { target: { value: 'Ad' } });
  fireEvent.click(screen.getByRole('button', { name: 'Submit for AI review' }));
  expect(screen.getByRole('alert')).toHaveTextContent('Enter a title');
  expect(create).not.toHaveBeenCalled();

  const file = new File(['# Synthetic ad'], 'offer.md', { type: 'text/markdown' });
  Object.defineProperty(file, 'text', { value: () => Promise.resolve('# Synthetic ad') });
  fireEvent.change(screen.getByLabelText(/Upload plain text/), { target: { files: [file] } });
  await waitFor(() =>
    expect(screen.getByLabelText('Advertisement content')).toHaveValue('# Synthetic ad'),
  );
  fireEvent.change(screen.getByLabelText(/Upload plain text/), {
    target: { files: [new File(['data'], 'offer.pdf', { type: 'application/pdf' })] },
  });
  expect(screen.getByRole('alert')).toHaveTextContent('Choose a plain-text or Markdown file');
});

test('shows progress and links to a persisted failed review', async () => {
  let fail: (reason: Error) => void = () => {};
  const pending = new Promise<never>((_, reject) => {
    fail = reject;
  });
  const create = vi.spyOn(workflowApi, 'create').mockReturnValue(pending);
  const open = vi.fn();
  render(<NewSubmissionForm role="marketing" onOpen={open} onCancel={() => {}} />);
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Synthetic offer' } });
  fireEvent.change(screen.getByLabelText('Advertisement content'), {
    target: { value: 'Ad text' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Submit for AI review' }));
  expect(screen.getByRole('status')).toHaveTextContent('running AI review');
  expect(create).toHaveBeenCalledOnce();
  fail(new ApiError(504, 'review_failed', 'The AI review failed.', 'submission-1'));
  expect(await screen.findByRole('alert')).toHaveTextContent('The submission was saved.');
  fireEvent.click(screen.getByRole('button', { name: 'Open failed review' }));
  expect(open).toHaveBeenCalledWith('submission-1');
});

test('reuses the idempotency key when an unchanged submission loses its response', async () => {
  const create = vi
    .spyOn(workflowApi, 'create')
    .mockRejectedValue(new TypeError('Network unavailable'));
  render(<NewSubmissionForm role="marketing" onOpen={() => {}} onCancel={() => {}} />);
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Synthetic offer' } });
  fireEvent.change(screen.getByLabelText('Advertisement content'), {
    target: { value: 'Ad text' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Submit for AI review' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('outcome may be unknown');
  fireEvent.click(screen.getByRole('button', { name: 'Submit for AI review' }));
  await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
  expect(create.mock.calls[0][2]).toBe(create.mock.calls[1][2]);
});
