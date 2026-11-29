import '../../../campaigns/domain/entities/campaign_entity.dart';
import '../entities/support_summary_entity.dart';
import '../entities/support_user_entity.dart';

abstract class SupportRepository {
  Future<SupportSummaryEntity> getSummary();
  Future<List<CampaignEntity>> getCampaigns();
  Future<void> approve(
    int campaignId, {
    int? supportId,
    required bool manualReviewConfirmed,
    String? note,
  });
  Future<void> reject(int campaignId, String note);
  Future<void> invalidate(int campaignId, String motivo);
  Future<void> delete(int campaignId, String motivo);
  Future<void> restore(int campaignId);
  Future<List<SupportUserEntity>> getUsers();
  Future<void> blockUser(int userId);
  Future<void> unblockUser(int userId);
}
