import { render, screen } from '@testing-library/react';
import { App } from './App';

test('shows the foundation scope and human decision authority', () => {
  render(<App />);
  expect(screen.getByRole('heading', { name: /marketing compliance pre-review/i })).toBeVisible();
  expect(screen.getByText(/workflow is not available yet/i)).toBeVisible();
  expect(screen.getByText(/compliance retains responsibility/i)).toBeVisible();
});
