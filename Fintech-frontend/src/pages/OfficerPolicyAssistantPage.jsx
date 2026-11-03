import React from 'react';
import OfficerShell from '../components/OfficerShell';
import OfficerPolicyAssistant from '../components/OfficerPolicyAssistant';

export default function OfficerPolicyAssistantPage() {
  return (
    <OfficerShell>
      <main className="p-4 md:p-8 max-w-5xl mx-auto h-[calc(100vh-73px)]">
        <OfficerPolicyAssistant embedded />
      </main>
    </OfficerShell>
  );
}
