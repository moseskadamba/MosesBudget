from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AccountBalance, Category, Earning, Expense, Source


class AccountBalanceDashboardTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='account-user', password='test-pass')
		self.client.force_login(self.user)
		AccountBalance.objects.create(
			user=self.user,
			account_name='Checking',
			account_type='bank',
			balance='125.50',
		)
		AccountBalance.objects.create(
			user=self.user,
			account_name='Job Funds',
			account_type='jobs',
			balance='75.25',
		)

	def test_dashboard_shows_total_and_accessible_balances(self):
		response = self.client.get(reverse('expenses:account_dashboard_main'))

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.context['total_balance'], 200.75)
		self.assertEqual(response.context['accessible_balance'], 125.5)
		self.assertContains(response, 'Total Funds')
		self.assertContains(response, 'Accessible Money')


class AccountBalanceAjaxEditTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='account-edit-user', password='test-pass')
		self.client.force_login(self.user)
		self.account = AccountBalance.objects.create(
			user=self.user,
			account_name='Checking',
			account_type='bank',
			balance='125.50',
		)
		AccountBalance.objects.create(
			user=self.user,
			account_name='Job Funds',
			account_type='jobs',
			balance='75.25',
		)
		self.url = reverse('expenses:edit_account_balance', args=[self.account.pk])

	def test_ajax_edit_returns_updated_account_and_balance_totals(self):
		response = self.client.post(
			self.url,
			{
				'account_name': 'Updated Checking',
				'account_type': 'bank',
				'balance': '200.00',
				'notes': '',
			},
			HTTP_X_REQUESTED_WITH='XMLHttpRequest',
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.json()['status'], 'success')
		self.assertEqual(response.json()['account']['name'], 'Updated Checking')
		self.assertEqual(response.json()['total_balance'], '275.25')
		self.assertEqual(response.json()['accessible_balance'], '200.00')
		self.account.refresh_from_db()
		self.assertEqual(self.account.account_name, 'Updated Checking')
		self.assertEqual(str(self.account.balance), '200.00')

	def test_ajax_edit_returns_validation_error_without_saving(self):
		response = self.client.post(
			self.url,
			{
				'account_name': '',
				'account_type': 'bank',
				'balance': '125.50',
				'notes': '',
			},
			HTTP_X_REQUESTED_WITH='XMLHttpRequest',
		)

		self.assertEqual(response.status_code, 400)
		self.assertEqual(response.json()['status'], 'error')
		self.account.refresh_from_db()
		self.assertEqual(self.account.account_name, 'Checking')


class DailyLedgerPaginationTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='ledger-user', password='test-pass')
		self.client.force_login(self.user)
		self.url = reverse('expenses:daily_ledger')

	def test_ledger_accepts_supported_page_sizes(self):
		for page_size in (10, 20, 50, 100):
			with self.subTest(page_size=page_size):
				response = self.client.get(self.url, {'per_page': page_size})

				self.assertEqual(response.status_code, 200)
				self.assertEqual(response.context['ledger_data'].paginator.per_page, page_size)
				self.assertContains(response, f'<option value="{page_size}" selected>')

	def test_ledger_uses_default_page_size_for_invalid_selection(self):
		response = self.client.get(self.url, {'per_page': 'invalid'})

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.context['ledger_data'].paginator.per_page, 10)


class EarningChartFilterTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='earning-chart-user', password='test-pass')
		self.client.force_login(self.user)
		self.source = Source.objects.create(user=self.user, name='Salary')
		self.url = reverse('expenses:earning_list')

	def test_year_filter_returns_only_current_year_chart_data(self):
		current_year = timezone.now().year
		Earning.objects.create(
			user=self.user,
			source=self.source,
			amount='125.00',
			date=date(current_year, 1, 1),
		)
		Earning.objects.create(
			user=self.user,
			source=self.source,
			amount='75.00',
			date=date(current_year - 1, 12, 31),
		)

		response = self.client.get(self.url, {'timeframe': 'year'})

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.context['chart_labels'], ['Salary'])
		self.assertEqual(response.context['chart_values'], [15625.0])

	def test_chart_canvas_is_present_when_initial_filter_has_no_data(self):
		response = self.client.get(self.url)

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, '<canvas id="earningChart"></canvas>')
		self.assertContains(response, 'id="earning-chart-empty"')


class EarningReportDetailsTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='earning-report-user', password='test-pass')
		self.client.force_login(self.user)
		self.source = Source.objects.create(user=self.user, name='Salary')
		self.url = reverse('expenses:earning_reports')
		Earning.objects.create(
			user=self.user,
			source=self.source,
			amount='10.00',
			description='March pay',
			status='paid',
			date=date(2026, 3, 10),
		)
		Earning.objects.create(
			user=self.user,
			source=self.source,
			amount='5.00',
			description='Side work',
			status='in_progress',
			date=date(2026, 3, 12),
		)
		Earning.objects.create(
			user=self.user,
			source=self.source,
			amount='30.00',
			description='April pay',
			status='paid',
			date=date(2026, 4, 1),
		)
		Earning.objects.create(
			user=self.user,
			source=self.source,
			amount='40.00',
			description='Last year pay',
			status='paid',
			date=date(2025, 3, 10),
		)

	def test_period_details_include_matching_earnings_and_status(self):
		periods = [
			('daily', '2026-03-10', ['March pay']),
			('weekly', '2026-03-09', ['March pay', 'Side work']),
			('monthly', '2026-03-01', ['March pay', 'Side work']),
			('yearly', '2026-01-01', ['March pay', 'Side work', 'April pay']),
		]

		for filter_type, period, expected_descriptions in periods:
			with self.subTest(filter_type=filter_type):
				response = self.client.get(self.url, {
					'details_filter': filter_type,
					'details_period': period,
					'status': 'all',
				}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

				self.assertEqual(response.status_code, 200)
				items = response.json()['items']
				self.assertEqual([item['description'] for item in items], expected_descriptions)
				self.assertEqual(items[0]['source'], 'Salary')
				self.assertEqual(items[0]['status'], 'Paid')
				self.assertEqual(items[0]['amount'], '1250.00')

	def test_details_respect_selected_status(self):
		response = self.client.get(self.url, {
			'details_filter': 'monthly',
			'details_period': '2026-03-01',
			'status': 'paid',
		}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

		self.assertEqual(response.status_code, 200)
		self.assertEqual([item['description'] for item in response.json()['items']], ['March pay'])

	def test_only_period_rows_are_clickable(self):
		response = self.client.get(self.url, {'filter': 'daily'})
		content = response.content.decode()

		self.assertEqual(response.status_code, 200)
		self.assertIn('class="earning-report-row" data-period="2026-03-10"', content)
		self.assertIn('<thead class="table-light">\n                    <tr>', content)
		self.assertContains(response, 'id="earning-amount-sort"')


class ExpenseAmountSortingTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='sort-user', password='test-pass')
		self.client.force_login(self.user)
		Expense.objects.create(user=self.user, amount='30.00', date=date(2026, 1, 1), description='Higher')
		Expense.objects.create(user=self.user, amount='10.00', date=date(2026, 1, 2), description='Lower')

	def test_expense_list_sorts_amount_ascending_and_descending(self):
		url = reverse('expenses:home')

		ascending = self.client.get(url, {'timeframe': 'all', 'sort': 'amount', 'direction': 'asc'})
		descending = self.client.get(url, {'timeframe': 'all', 'sort': 'amount', 'direction': 'desc'})

		self.assertEqual(ascending.status_code, 200)
		self.assertEqual(descending.status_code, 200)
		self.assertEqual([expense.amount for expense in ascending.context['expenses']], [10, 30])
		self.assertEqual([expense.amount for expense in descending.context['expenses']], [30, 10])
		self.assertEqual(ascending.context['next_amount_direction'], 'desc')
		self.assertEqual(descending.context['next_amount_direction'], 'asc')


class ExpenseMonthYearFilteringTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='date-filter-user', password='test-pass')
		self.client.force_login(self.user)
		Expense.objects.create(user=self.user, amount='30.00', date=date(2026, 2, 1), description='Target month')
		Expense.objects.create(user=self.user, amount='10.00', date=date(2026, 3, 1), description='Other month')
		Expense.objects.create(user=self.user, amount='20.00', date=date(2025, 2, 1), description='Other year')

	def test_month_and_year_filter_expenses_together(self):
		response = self.client.get(reverse('expenses:home'), {'month': '2', 'year': '2026'})

		self.assertEqual(response.status_code, 200)
		self.assertEqual([expense.description for expense in response.context['expenses']], ['Target month'])
		self.assertEqual(response.context['selected_month'], '2')
		self.assertEqual(response.context['selected_year'], '2026')
		self.assertContains(response, 'value="2026"')
		self.assertNotContains(response, '2,026')


class ExpenseReportDetailsTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='report-detail-user', password='test-pass')
		self.client.force_login(self.user)
		self.category = Category.objects.create(user=self.user, name='Groceries')
		self.url = reverse('expenses:expense_reports')
		self.expenses = [
			Expense.objects.create(user=self.user, amount='12.50', category=self.category, description='Apples', date=date(2026, 3, 10)),
			Expense.objects.create(user=self.user, amount='8.00', category=self.category, description='Bread', date=date(2026, 3, 12)),
			Expense.objects.create(user=self.user, amount='30.00', category=self.category, description='Other month', date=date(2026, 4, 1)),
			Expense.objects.create(user=self.user, amount='40.00', category=self.category, description='Other year', date=date(2025, 3, 10)),
		]

	def test_period_details_include_matching_expense_fields_for_each_granularity(self):
		periods = [
			('daily', '2026-03-10', ['Apples']),
			('weekly', '2026-03-09', ['Apples', 'Bread']),
			('monthly', '2026-03-01', ['Apples', 'Bread']),
			('yearly', '2026-01-01', ['Apples', 'Bread', 'Other month']),
		]

		for filter_type, period, expected_descriptions in periods:
			with self.subTest(filter_type=filter_type):
				response = self.client.get(self.url, {
					'details_filter': filter_type,
					'details_period': period,
				}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

				self.assertEqual(response.status_code, 200)
				items = response.json()['items']
				self.assertEqual([item['description'] for item in items], expected_descriptions)
				self.assertEqual(items[0]['category'], 'Groceries')
				self.assertEqual(items[0]['amount'], '12.50')
				self.assertEqual(items[0]['date'], 'Mar 10, 2026')

	def test_invalid_period_details_are_rejected(self):
		response = self.client.get(self.url, {
			'details_filter': 'daily',
			'details_period': 'not-a-date',
		})

		self.assertEqual(response.status_code, 400)
		self.assertIn('error', response.json())

	def test_only_period_data_rows_are_clickable(self):
		response = self.client.get(self.url, {'filter': 'daily'})
		content = response.content.decode()

		self.assertEqual(response.status_code, 200)
		self.assertIn('<thead class="table-light">\n                    <tr>', content)
		self.assertIn('class="expense-report-row" data-period="2026-03-10"', content)
		self.assertContains(response, 'id="expense-amount-sort"')

	def test_chart_canvas_is_rendered_when_filter_has_no_data(self):
		response = self.client.get(reverse('expenses:home'), {'month': '1', 'year': '1900'})

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, '<canvas id="expenseChart"></canvas>', html=True)
		self.assertContains(response, 'id="chart-empty-state"')


class ExpenseAjaxEditTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='edit-user', password='test-pass')
		self.client.force_login(self.user)
		self.category = Category.objects.create(
			user=self.user,
			name='Food',
		)
		self.expense = Expense.objects.create(
			user=self.user,
			amount='30.00',
			date=date(2026, 1, 1),
			description='Lunch',
			category=self.category,
		)

	def test_ajax_edit_returns_updated_expense_data(self):
		response = self.client.post(
			reverse('expenses:edit_expense_dashboard', args=[self.expense.pk]),
			{
				'amount': '45.50',
				'category': self.category.pk,
				'date': '2026-01-02',
				'description': 'Dinner',
			},
			HTTP_X_REQUESTED_WITH='XMLHttpRequest',
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.json()['status'], 'success')
		self.assertEqual(response.json()['expense']['description'], 'Dinner')
		self.assertEqual(response.json()['expense']['raw_amount'], '45.50')
		self.expense.refresh_from_db()
		self.assertEqual(self.expense.description, 'Dinner')

	def test_edit_button_renders_large_amount_without_grouping_separator(self):
		self.expense.amount = '1234.56'
		self.expense.save()

		response = self.client.get(reverse('expenses:home'), {'timeframe': 'all'})

		self.assertContains(response, 'data-amount="1234.56"')
		self.assertNotContains(response, 'data-amount="1,234.56"')
