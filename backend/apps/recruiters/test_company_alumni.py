
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.alumni.models import AlumniProfile
from apps.opportunities.models import Opportunity
from apps.recruiters.models import Company, CompanyAlumniEmployment

from django.db import IntegrityError, transaction

class CompanyAlumniTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.student = User.objects.create_user(
            username="test_student",
            email="student@example.com",
            password="TestPassword123!",
            role=User.Role.STUDENT,
        )

        self.alumni_user = User.objects.create_user(
            username="test_alumni",
            email="alumni@example.com",
            password="TestPassword123!",
            first_name="Test",
            last_name="Alumni",
            role=User.Role.ALUMNI,
        )

        self.company = Company.objects.create(
            name="Test Company",
            industry="Technology",
            contact_email="hr@example.com",
            verification_status="VERIFIED",
        )

        self.alumni = AlumniProfile.objects.create(
            user=self.alumni_user,
            department="Computer Science",
            degree_programme="B.Tech",
            graduation_year=2025,
            verification_status="VERIFIED",
            is_open_to_referrals=True,
        )

        self.employment = CompanyAlumniEmployment.objects.create(
            company=self.company,
            alumni=self.alumni,
            designation="Software Engineer",
            employment_status="CURRENT",
            verification_status="VERIFIED",
        )

        self.opportunity = Opportunity.objects.create(
            company=self.company,
            created_by=self.alumni_user,
            title="Software Engineer Intern",
            description="Test internship opportunity.",
            opportunity_type="INTERNSHIP",
            work_mode="REMOTE",
            location="India",
            application_deadline=timezone.now() + timedelta(days=30),
            application_method="PLATFORM",
            status="PUBLISHED",
            published_at=timezone.now(),
        )

        self.alumni_url = reverse(
            "company-verified-alumni",
            kwargs={"company_id": self.company.id},
        )

        self.opportunity_url = reverse(
            "opportunity-detail",
            kwargs={"pk": self.opportunity.id},
        )

    def test_student_can_view_verified_alumni(self):
        self.client.force_authenticate(user=self.student)

        response = self.client.get(self.alumni_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["full_name"],
            "Test Alumni",
        )

    def test_non_student_cannot_view_company_alumni(self):
        self.client.force_authenticate(user=self.alumni_user)

        response = self.client.get(self.alumni_url)

        self.assertEqual(response.status_code, 403)

    def test_pending_employment_is_excluded(self):
        self.employment.verification_status = "PENDING"
        self.employment.save()

        self.client.force_authenticate(user=self.student)
        response = self.client.get(self.alumni_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 0)

    def test_former_employee_is_excluded(self):
        self.employment.employment_status = "FORMER"
        self.employment.save()

        self.client.force_authenticate(user=self.student)
        response = self.client.get(self.alumni_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 0)

    def test_inactive_alumni_is_excluded(self):
        self.alumni_user.is_active = False
        self.alumni_user.save()

        self.client.force_authenticate(user=self.student)
        response = self.client.get(self.alumni_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 0)

    def test_unverified_alumni_profile_is_excluded(self):
        self.alumni.verification_status = "PENDING"
        self.alumni.save()

        self.client.force_authenticate(user=self.student)
        response = self.client.get(self.alumni_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 0)

    def test_unverified_company_is_not_accessible(self):
        self.company.verification_status = "PENDING"
        self.company.save()

        self.client.force_authenticate(user=self.student)
        response = self.client.get(self.alumni_url)

        self.assertEqual(response.status_code, 404)

    def test_opportunity_contains_verified_alumni(self):
        self.client.force_authenticate(user=self.student)

        response = self.client.get(self.opportunity_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            len(response.data["verified_company_alumni"]),
            1,
        )
        self.assertEqual(
            response.data["verified_company_alumni"][0]["full_name"],
            "Test Alumni",
        )

    def test_non_student_cannot_view_embedded_alumni(self):
        self.client.force_authenticate(user=self.alumni_user)

        response = self.client.get(self.opportunity_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["verified_company_alumni"],
            [],
        )

    def test_duplicate_employment_without_start_date(self):
        self.employment.employment_status = "FORMER"
        self.employment.save()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CompanyAlumniEmployment.objects.create(
                    company=self.company,
                    alumni=self.alumni,
                    designation="Software Engineer",
                    employment_status="FORMER",
                    start_date=None,
                )

    def test_duplicate_current_employment(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CompanyAlumniEmployment.objects.create(
                    company=self.company,
                    alumni=self.alumni,
                    designation="Senior Software Engineer",
                    employment_status="CURRENT",
                    start_date=timezone.now().date(),
                )

    def test_current_employee_cannot_have_end_date(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.employment.end_date = timezone.now().date()
                self.employment.save()

