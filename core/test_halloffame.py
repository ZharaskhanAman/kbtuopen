from django.test import TestCase
from django.urls import reverse

from core.archive_data import EDITIONS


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
        self.assertContains(response, 'Sponsored by Nace.ai, DeepInfra, Diana Bayandina')
        self.assertEqual(self.sponsors('2019'), '')
