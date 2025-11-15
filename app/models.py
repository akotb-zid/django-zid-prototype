from django.db import models
from django.contrib.auth.models import User

class Store(models.Model):
    """Model to store Zid store information and OAuth tokens."""
    store_id = models.CharField(max_length=255, unique=True, help_text="Zid store ID from API")
    store_name = models.CharField(max_length=255, help_text="Store name from Zid")
    access_token = models.TextField(help_text="OAuth access token")
    refresh_token = models.TextField(null=True, blank=True, help_text="OAuth refresh token if available")
    token_type = models.CharField(max_length=50, default="Bearer", help_text="Token type (usually Bearer)")
    expires_at = models.DateTimeField(null=True, blank=True, help_text="When the token expires")
    raw_response = models.JSONField(null=True, blank=True, help_text="Full OAuth response stored as JSON")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.store_name} (ID: {self.store_id})"

    def is_token_valid(self):
        """Check if token is still valid (basic check)."""
        if not self.expires_at:
            return True
        from django.utils import timezone
        return timezone.now() < self.expires_at


class UserStore(models.Model):
    """Model to link users to their stores (many-to-many with metadata)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='user_stores')
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='user_stores')
    role = models.CharField(
        max_length=50,
        default='owner',
        choices=[('owner', 'Owner'), ('admin', 'Admin'), ('viewer', 'Viewer')],
        help_text="User's role for this store"
    )
    is_primary = models.BooleanField(default=False, help_text="Primary store for quick access")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [['user', 'store']]
        ordering = ['-is_primary', '-created_at']

    def __str__(self):
        return f"{self.user.username} -> {self.store.store_name} ({self.role})"
