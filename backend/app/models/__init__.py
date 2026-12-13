# ─── Import all models so Alembic autogenerate can detect all tables ──────────
# Import order matters: Base → independent → dependent

from app.core.database import Base  # noqa: F401  (must be first)

from app.models.role import Role                                    # noqa: F401
from app.models.permission import Permission                        # noqa: F401
from app.models.role_permission import RolePermission              # noqa: F401
from app.models.user import User                                    # noqa: F401
from app.models.notification import Notification                    # noqa: F401
from app.models.student_teacher import StudentTeacher              # noqa: F401
from app.models.lesson_category import LessonCategory              # noqa: F401
from app.models.lesson import Lesson                               # noqa: F401
from app.models.vocabulary import Vocabulary                        # noqa: F401
from app.models.course import Course, CourseStatus                 # noqa: F401
from app.models.course_enrollment import CourseEnrollment           # noqa: F401
from app.models.classroom import Classroom                         # noqa: F401
from app.models.comment import Comment                             # noqa: F401
from app.models.review import Review                               # noqa: F401
from app.models.activity_log import ActivityLog                    # noqa: F401
from app.models.practice_suggestion import PracticeSuggestion      # noqa: F401
from app.models.practice_session import PracticeSession            # noqa: F401
from app.models.practice_detail import PracticeDetail              # noqa: F401
from app.models.practice_history import PracticeHistory            # noqa: F401
from app.models.expert_upgrade_request import ExpertUpgradeRequest # noqa: F401
from app.models.conversation import Conversation                   # noqa: F401
from app.models.conversation_participant import ConversationParticipant  # noqa: F401
from app.models.message import Message                             # noqa: F401
from app.models.message_attachment import MessageAttachment        # noqa: F401
from app.models.message_hidden import MessageHidden                # noqa: F401
from app.models.learning_resource import LearningResource          # noqa: F401
from app.models.resource_usage import ResourceUsage                # noqa: F401
from app.models.learning_path import LearningPath                  # noqa: F401
from app.models.learning_path_topic import LearningPathTopic       # noqa: F401
from app.models.student_learning_path import StudentLearningPath   # noqa: F401
from app.models.student_topic_progress import StudentTopicProgress # noqa: F401
from app.models.password_reset_code import PasswordResetCode     # noqa: F401
from app.models.announcement import Announcement                 # noqa: F401
from app.models.system_setting import SystemSetting              # noqa: F401
from app.models.guest_learning_event import GuestLearningEvent  # noqa: F401
from app.models.spelling_clip import SpellingClip  # noqa: F401
from app.models import learning_path_hooks  # noqa: F401,E402  (đăng ký hook ORM)

__all__ = [
    "Base",
    "Role",
    "Permission",
    "RolePermission",
    "User",
    "Notification",
    "StudentTeacher",
    "LessonCategory",
    "Lesson",
    "Vocabulary",
    "Course",
    "CourseStatus",
    "CourseEnrollment",
    "Classroom",
    "Comment",
    "Review",
    "ActivityLog",
    "PracticeSuggestion",
    "PracticeSession",
    "PracticeDetail",
    "PracticeHistory",
    "ExpertUpgradeRequest",
    "Conversation",
    "ConversationParticipant",
    "Message",
    "MessageAttachment",
    "MessageHidden",
    "LearningResource",
    "ResourceUsage",
    "LearningPath",
    "LearningPathTopic",
    "StudentLearningPath",
    "StudentTopicProgress",
    "PasswordResetCode",
    "Announcement",
    "SystemSetting",
    "GuestLearningEvent",
    "SpellingClip",
]
