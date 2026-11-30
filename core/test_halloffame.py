from django.test import TestCase
from django.urls import reverse

from core.archive_data import EDITIONS
from core.models import ContestSettings


class HallOfFameTests(TestCase):
    def test_podium_contains_only_official_teams(self):
        response = self.client.get(reverse('halloffame'))
        self.assertEqual(response.status_code, 200)
        for edition in response.context['editions']:
            self.assertLessEqual(len(edition['podium']), 3)
            self.assertTrue(all(not t['unofficial'] for t in edition['podium']))

    def test_fall_2026_podium_skips_unofficial_leaders(self):
        response = self.client.get(reverse('halloffame'))
        fall = next(e for e in response.context['editions'] if e['edition'] == '2026 Fall')
        self.assertEqual(
            [t['team'] for t in fall['podium']],
            [
                'IITU: Nova',
                'РФМШ + МУИТ: aaaaaaaaa ni bante psh pon ya ni pri dilah',
                'New Uzbekistan University: Three Dinosaurs',
            ],
        )

    def test_archive_lists_every_fall_2026_team_with_unofficial_flag(self):
        fall = next(e for e in EDITIONS if e['edition'] == '2026 Fall')
        self.assertEqual(len(fall['teams']), 205)
        self.assertTrue(fall['teams'][0]['unofficial'])
        response = self.client.get(reverse('archive'), {'edition': '2026 Fall'})
        self.assertContains(response, 'Soooooooooo-fi-ia')
        self.assertContains(response, 'badge-unofficial')


class ArchiveMedalsTests(TestCase):
    def test_only_official_teams_get_medals(self):
        response = self.client.get(reverse('archive'), {'edition': '2026 Fall'})
        teams = response.context['selected']['teams']
        medalled = [t for t in teams if t['medal']]
        self.assertEqual([t['medal'] for t in medalled], ['gold', 'silver', 'bronze'])
        self.assertTrue(all(not t['unofficial'] for t in medalled))
        self.assertEqual(medalled[0]['team'], 'IITU: Nova')


class ArchiveSponsorsTests(TestCase):
    def sponsors(self, edition):
        return self.client.get(reverse('archive'), {'edition': edition}).context['selected']['sponsors']

    def test_2026_sponsors(self):
        self.assertEqual(self.sponsors('2026 Fall'), 'Nace.ai, DeepInfra, Diana Bayandina')
        self.assertEqual(self.sponsors('2026 Spring'), 'Nace.ai, DeepInfra, Diana Bayandina')

    def test_2022_to_2025_sponsored_by_khan_group(self):
        for edition in ('2025 Fall', '2025 Spring', '2024 Fall', '2023 Spring', '2022 Spring'):
            self.assertEqual(self.sponsors(edition), 'Khan Group')

    def test_page_shows_sponsors_line_and_older_editions_have_none(self):
        response = self.client.get(reverse('archive'), {'edition': '2026 Fall'})
        self.assertContains(response, 'Sponsored by')
        self.assertEqual(
            [s['name'] for s in response.context['selected']['sponsor_list']],
            ['Nace.ai', 'DeepInfra', 'Diana Bayandina'],
        )
        self.assertContains(response, 'href="https://nace.ai"')
        self.assertContains(response, 'Diana Bayandina')
        self.assertEqual(self.sponsors('2019'), '')
        self.assertNotContains(self.client.get(reverse('archive'), {'edition': '2019'}), 'Sponsored by')


class ResultsHomeTests(TestCase):
    def setUp(self):
        settings = ContestSettings.load()
        settings.is_registration_open = False
        settings.save()

    def test_prizes_live_in_their_own_section_not_in_winners(self):
        html = self.client.get('/').content.decode()
        winners = html[html.index('id="winners"'):html.index('id="prizes"')]
        self.assertNotIn('300K KZT', winners)
        self.assertIn('300K KZT', html[html.index('id="prizes"'):])
        self.assertIn('Best women', html[html.index('id="prizes"'):])

    def test_home_shows_fall_2026_results(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        results = response.context['results']
        self.assertEqual(results['played'], 205)
        self.assertEqual(
            [t['team'] for t in results['podium']][0], 'IITU: Nova')
        self.assertEqual([t['medal'] for t in results['podium']], ['gold', 'silver', 'bronze'])
        self.assertContains(response, 'Diana Bayandina')
        self.assertNotContains(response, 'id="countdown"')


class RegistrationHomeTests(TestCase):
    def test_open_registration_shows_countdown_schedule_and_prizes(self):
        settings = ContestSettings.load()
        settings.is_registration_open = True
        settings.save()
        response = self.client.get('/')
        self.assertContains(response, 'id="countdown"')
        self.assertContains(response, 'id="schedule"')
        self.assertContains(response, 'id="prizes"')
        self.assertContains(response, 'Register your team')
        self.assertNotContains(response, 'id="winners"')
        self.assertContains(response, 'registration is open')

    def test_closed_registration_switches_to_results(self):
        settings = ContestSettings.load()
        settings.is_registration_open = False
        settings.save()
        response = self.client.get('/')
        self.assertContains(response, 'id="winners"')
        self.assertNotContains(response, 'id="countdown"')
        self.assertNotContains(response, 'Register your team')


class HomeTextsFromSettingsTests(TestCase):
    def configure(self, **fields):
        settings = ContestSettings.load()
        for name, value in fields.items():
            setattr(settings, name, value)
        settings.save()

    def test_defaults_render_the_current_headline(self):
        self.configure(is_registration_open=True)
        response = self.client.get('/')
        self.assertContains(response, '36th edition · Almaty, KBTU, November 22, 2026')
        self.assertContains(response, 'KBTU Open <span>Fall 2026</span>')
        self.assertContains(response, 'data-start="2026-11-22T07:00:00+00:00"')

    def test_edition_season_and_start_come_from_contest_settings(self):
        from datetime import datetime, timezone
        self.configure(
            is_registration_open=True,
            edition_number='37th',
            season='Spring 2027',
            start_at=datetime(2027, 4, 5, 7, 0, tzinfo=timezone.utc),
        )
        response = self.client.get('/')
        self.assertContains(response, '37th edition · Almaty, KBTU, April 5, 2027')
        self.assertContains(response, 'KBTU Open <span>Spring 2027</span>')
        self.assertContains(response, 'og:title" content="KBTU Open Spring 2027: registration is open"')

    def test_results_mode_uses_the_same_fields(self):
        self.configure(is_registration_open=False, season='Spring 2027')
        response = self.client.get('/')
        self.assertContains(response, 'KBTU Open <span>Spring 2027</span>')
        self.assertNotContains(response, 'registration is open')
