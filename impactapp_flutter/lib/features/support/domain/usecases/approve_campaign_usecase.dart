import '../repositories/support_repository.dart';

class ApproveCampaignUseCase {
  final SupportRepository repository;
  ApproveCampaignUseCase(this.repository);

  Future<void> call(
    int campaignId, {
    int? supportId,
    required bool manualReviewConfirmed,
    String? note,
  }) {
    return repository.approve(
      campaignId,
      supportId: supportId,
      manualReviewConfirmed: manualReviewConfirmed,
      note: note,
    );
  }
}
