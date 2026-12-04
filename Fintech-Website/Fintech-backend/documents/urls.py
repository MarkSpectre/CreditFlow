from django.urls import path

from .views import DocumentDeleteView, DocumentListCreateView, DocumentSignedUrlView

urlpatterns = [
    path('', DocumentListCreateView.as_view()),
    path('<int:pk>/url/', DocumentSignedUrlView.as_view()),
    path('<int:pk>/', DocumentDeleteView.as_view()),
]
