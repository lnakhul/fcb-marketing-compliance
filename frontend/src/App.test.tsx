import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { App } from './App';
import { workflowApi } from './api/client';

afterEach(() => {
  vi.restoreAllMocks();
});

test('switches demo roles and filters the submission dashboard', async () => {
  const list = vi.spyOn(workflowApi, 'list').mockResolvedValue([
    {
      id: 'one',
      title: 'Checking campaign',
      channel: 'web',
      product_type: 'deposit',
      status: 'AI_REVIEWED',
      current_version_number: 1,
      revision: 3,
      created_by: 'marketing',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    },
  ]);
  render(<App />);
  expect(await screen.findByText('Checking campaign')).toBeVisible();
  fireEvent.change(screen.getByLabelText('Filter by status'), { target: { value: 'APPROVED' } });
  expect(screen.getByText('No submissions match this view.')).toBeVisible();
  fireEvent.change(screen.getByLabelText('Demo role'), { target: { value: 'compliance' } });
  await waitFor(() => expect(list).toHaveBeenLastCalledWith('compliance'));
  expect(screen.queryByRole('button', { name: 'New submission' })).not.toBeInTheDocument();
  expect(screen.getByText(/not authentication/i)).toBeVisible();
});

test('surfaces dashboard API errors and permits retry', async () => {
  vi.spyOn(workflowApi, 'list')
    .mockRejectedValueOnce(new Error('Service unavailable'))
    .mockResolvedValue([]);
  render(<App />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('No submissions match this view.')).toBeVisible();
});
